import datetime
import json
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Sequence

from teleop_uploader.client import TeleopClient, UploadError

DEFAULT_PENDING_DIR = Path.home() / ".teleop_uploader" / "pending"

# The first camera in `camera_names` is treated as the primary feed and
# stored as "video.mp4" -- that's the one the dashboard plays back and
# charts against. Additional cameras are uploaded too (as "cam_<name>.mp4")
# but the MVP viewer doesn't do synced multi-camera playback yet.
PRIMARY_VIDEO_FILENAME = "video.mp4"


class EpisodeRecorder:
    """Buffers one teleoperation episode (images + actions) and uploads it.

    Usage:
        client = TeleopClient(api_url="https://your-domain/api", robot_api_key="rk_...")
        rec = EpisodeRecorder(client, task_name="pick_and_place", camera_names=["front"], fps=30)
        while not done:
            rec.add_frame(images={"front": rgb_frame}, action=action_vec, state=state_vec)
        rec.finish(success=True)
    """

    def __init__(
        self,
        client: TeleopClient,
        task_name: str,
        operator: Optional[str] = None,
        camera_names: Sequence[str] = ("front",),
        fps: int = 30,
        tags: Optional[List[str]] = None,
        work_dir: Optional[str] = None,
    ):
        if not camera_names:
            raise ValueError("camera_names must have at least one entry")

        self.client = client
        self.task_name = task_name
        self.operator = operator
        self.camera_names = list(camera_names)
        self.fps = fps
        self.tags = tags
        self.action_dim: Optional[int] = None

        # Doubles as the idempotency token sent to the backend: if finish()'s
        # upload retries (or a later flush-pending run) call create_episode
        # again for this same recording, the server recognizes it by this ID
        # and returns the existing episode instead of creating a duplicate.
        self._episode_uid = uuid.uuid4().hex
        self._work_dir = Path(work_dir) if work_dir else Path(tempfile.mkdtemp(prefix=f"episode_{self._episode_uid}_"))
        self._work_dir.mkdir(parents=True, exist_ok=True)

        self._writers = {}  # camera_name -> cv2.VideoWriter
        self._rows: List[dict] = []
        self._frame_count = 0
        self._started_at = datetime.datetime.utcnow()

    def _video_filename(self, camera_name: str) -> str:
        return PRIMARY_VIDEO_FILENAME if camera_name == self.camera_names[0] else f"cam_{camera_name}.mp4"

    def add_frame(
        self,
        images: Dict[str, "object"],
        action: Sequence[float],
        state: Optional[Sequence[float]] = None,
        timestamp: Optional[float] = None,
    ) -> None:
        import cv2

        if self.action_dim is None:
            self.action_dim = len(action)

        for cam_name, img in images.items():
            if cam_name not in self._writers:
                h, w = img.shape[:2]
                path = self._work_dir / self._video_filename(cam_name)
                fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                writer = cv2.VideoWriter(str(path), fourcc, self.fps, (w, h))
                if not writer.isOpened():
                    # cv2 doesn't raise on an unsupported codec/container --
                    # it hands back a writer whose .write() calls silently
                    # no-op, which would otherwise produce a 0-byte "success".
                    raise RuntimeError(
                        f"Failed to open video writer for camera '{cam_name}' (mp4v codec unavailable?)"
                    )
                self._writers[cam_name] = writer
                if self._frame_count == 0 and cam_name == self.camera_names[0]:
                    cv2.imwrite(str(self._work_dir / "thumbnail.jpg"), cv2.cvtColor(img, cv2.COLOR_RGB2BGR))

            frame_bgr = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            self._writers[cam_name].write(frame_bgr)

        row = {"timestamp": timestamp if timestamp is not None else time.time(), "frame_idx": self._frame_count}
        for i, v in enumerate(action):
            row[f"action_{i}"] = float(v)
        if state is not None:
            for i, v in enumerate(state):
                row[f"state_{i}"] = float(v)
        self._rows.append(row)
        self._frame_count += 1

    def finish(self, success: Optional[bool] = None) -> Optional[str]:
        """Encodes+uploads the episode. Returns the episode_id, or None if the
        upload failed and the episode was queued locally for a later retry."""
        import pyarrow as pa
        import pyarrow.parquet as pq

        for writer in self._writers.values():
            writer.release()

        table = pa.Table.from_pylist(self._rows) if self._rows else pa.table({"timestamp": [], "frame_idx": []})
        pq.write_table(table, self._work_dir / "data.parquet")

        meta = {
            "task_name": self.task_name,
            "operator": self.operator,
            "fps": self.fps,
            "action_dim": self.action_dim,
            "camera_names": self.camera_names,
            "tags": self.tags,
            "started_at": self._started_at.isoformat(),
            "ended_at": datetime.datetime.utcnow().isoformat(),
            "num_frames": self._frame_count,
            "success": success,
            "client_episode_id": self._episode_uid,
        }
        (self._work_dir / "meta.json").write_text(json.dumps(meta))

        try:
            episode_id = upload_episode_dir(self.client, self._work_dir, meta)
            shutil.rmtree(self._work_dir, ignore_errors=True)
            return episode_id
        except UploadError as exc:
            pending_dir = DEFAULT_PENDING_DIR
            pending_dir.mkdir(parents=True, exist_ok=True)
            dest = pending_dir / self._work_dir.name
            shutil.move(str(self._work_dir), str(dest))
            print(
                f"[teleop_uploader] upload failed ({exc}); episode saved locally at {dest}. "
                f"Run `teleop-uploader flush-pending` later to retry."
            )
            return None


def upload_episode_dir(client: TeleopClient, work_dir: Path, meta: dict) -> str:
    """Uploads an already-encoded episode directory (video/data/thumbnail +
    meta.json). Shared by EpisodeRecorder.finish() and the CLI's
    flush-pending command so a failed upload can be retried later without
    re-recording."""
    artifacts = []
    video_paths = {p.name: p for p in work_dir.glob("*.mp4")}
    for filename in video_paths:
        kind = "video" if filename == PRIMARY_VIDEO_FILENAME else "aux"
        artifacts.append({"name": filename, "content_type": "video/mp4", "kind": kind})
    artifacts.append({"name": "data.parquet", "content_type": "application/octet-stream", "kind": "data"})
    thumbnail_path = work_dir / "thumbnail.jpg"
    if thumbnail_path.exists():
        artifacts.append({"name": "thumbnail.jpg", "content_type": "image/jpeg", "kind": "thumbnail"})

    created = client.create_episode(
        task_name=meta["task_name"],
        operator=meta.get("operator"),
        fps=meta.get("fps"),
        action_dim=meta.get("action_dim"),
        camera_names=meta.get("camera_names"),
        tags=meta.get("tags"),
        started_at=meta.get("started_at"),
        artifacts=artifacts,
        client_episode_id=meta.get("client_episode_id"),
    )
    episode_id = created["episode_id"]
    upload_urls = created["upload_urls"]

    for filename, path in video_paths.items():
        client.upload_file(upload_urls[filename], str(path), "video/mp4")
    client.upload_file(upload_urls["data.parquet"], str(work_dir / "data.parquet"), "application/octet-stream")
    if thumbnail_path.exists():
        client.upload_file(upload_urls["thumbnail.jpg"], str(thumbnail_path), "image/jpeg")

    client.complete_episode(
        episode_id,
        num_frames=meta.get("num_frames"),
        ended_at=meta.get("ended_at"),
        success=meta.get("success"),
    )
    return episode_id

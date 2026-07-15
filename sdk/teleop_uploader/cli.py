import argparse
import json
import os
from pathlib import Path

from teleop_uploader.client import TeleopClient, UploadError
from teleop_uploader.recorder import DEFAULT_PENDING_DIR, upload_episode_dir


def flush_pending(pending_dir: str, api_url: str, robot_api_key: str) -> None:
    """Retries uploading any episode directories left behind by a previous
    failed EpisodeRecorder.finish() call. Safe to run on a cron/systemd timer
    on the robot control machine."""
    client = TeleopClient(api_url=api_url, robot_api_key=robot_api_key)
    root = Path(pending_dir)
    if not root.exists():
        print(f"no pending dir at {root}, nothing to do")
        return

    episode_dirs = [d for d in root.iterdir() if d.is_dir()]
    if not episode_dirs:
        print("no pending episodes")
        return

    for d in episode_dirs:
        meta_path = d / "meta.json"
        if not meta_path.exists():
            print(f"skipping {d}, no meta.json")
            continue
        meta = json.loads(meta_path.read_text())
        try:
            episode_id = upload_episode_dir(client, d, meta)
            print(f"uploaded {d.name} -> episode {episode_id}")
            import shutil

            shutil.rmtree(d, ignore_errors=True)
        except UploadError as exc:
            print(f"still failing for {d.name}: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="teleop-uploader")
    sub = parser.add_subparsers(dest="command", required=True)

    flush = sub.add_parser("flush-pending", help="retry uploading previously failed episodes")
    flush.add_argument("--pending-dir", default=str(DEFAULT_PENDING_DIR))
    flush.add_argument("--api-url", default=os.environ.get("TELEOP_API_URL", ""))
    flush.add_argument("--robot-api-key", default=os.environ.get("TELEOP_ROBOT_API_KEY", ""))

    args = parser.parse_args()

    if args.command == "flush-pending":
        if not args.api_url or not args.robot_api_key:
            parser.error("--api-url/--robot-api-key required (or set TELEOP_API_URL / TELEOP_ROBOT_API_KEY)")
        flush_pending(args.pending_dir, args.api_url, args.robot_api_key)


if __name__ == "__main__":
    main()

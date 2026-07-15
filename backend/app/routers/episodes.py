import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_robot, get_current_user, orgs_with_robot_access, user_can_view_episode, visible_robot_ids_for_org
from app.models import Episode, EpisodeStatus, Robot, Role, User, gen_uuid
from app.schemas import (
    EpisodeCompleteRequest,
    EpisodeCreate,
    EpisodeCreatedOut,
    EpisodeDetailOut,
    EpisodeFeedEvent,
    EpisodeListItem,
)
from app.storage import storage
from app.ws_manager import manager

router = APIRouter(prefix="/episodes", tags=["episodes"])


# ---- robot-facing upload flow (authenticated via robot API key) ----

@router.post("", response_model=EpisodeCreatedOut)
async def create_episode(payload: EpisodeCreate, db: Session = Depends(get_db), robot: Robot = Depends(get_current_robot)):
    if payload.client_episode_id:
        existing = (
            db.query(Episode)
            .filter(Episode.robot_id == robot.id, Episode.client_episode_id == payload.client_episode_id)
            .first()
        )
        if existing:
            # Retry of a call whose response was lost: re-presign the same
            # keys instead of minting a second episode. _presign_artifacts
            # may still fill in a key that a crashed first attempt never
            # reached, so persist any change.
            result = _presign_artifacts(existing, robot, payload)
            db.add(existing)
            db.commit()
            return result

    episode = Episode(
        id=gen_uuid(),  # assigned explicitly (not via the Column default, which only fires on flush)
        # so _presign_artifacts can build S3 keys before this row is ever committed.
        robot_id=robot.id,
        org_id=robot.org_id,
        client_episode_id=payload.client_episode_id,
        task_name=payload.task_name,
        operator=payload.operator,
        fps=payload.fps,
        action_dim=payload.action_dim,
        camera_names=payload.camera_names,
        tags=payload.tags,
        started_at=payload.started_at,
        status=EpisodeStatus.uploading,
    )
    result = _presign_artifacts(episode, robot, payload)
    db.add(episode)
    db.commit()
    db.refresh(episode)

    await manager.broadcast(
        EpisodeFeedEvent(type="episode_created", episode=_to_list_item(episode, robot)).model_dump(mode="json"),
        _can_view_factory(db, episode.robot_id, episode.org_id),
    )
    return result


def _presign_artifacts(episode: Episode, robot: Robot, payload: EpisodeCreate) -> EpisodeCreatedOut:
    upload_urls, keys = {}, {}
    for artifact in payload.artifacts:
        key = storage.build_key(robot.org_id, robot.id, episode.id, artifact.name)
        upload_urls[artifact.name] = storage.presigned_put(key, artifact.content_type)
        keys[artifact.name] = key

        if artifact.kind == "video" and not episode.video_key:
            episode.video_key = key
        elif artifact.kind == "data" and not episode.data_key:
            episode.data_key = key
        elif artifact.kind == "thumbnail" and not episode.thumbnail_key:
            episode.thumbnail_key = key

    return EpisodeCreatedOut(episode_id=episode.id, upload_urls=upload_urls, keys=keys)


@router.post("/{episode_id}/complete", response_model=EpisodeListItem)
async def complete_episode(
    episode_id: str,
    payload: EpisodeCompleteRequest,
    db: Session = Depends(get_db),
    robot: Robot = Depends(get_current_robot),
):
    episode = db.query(Episode).filter(Episode.id == episode_id, Episode.robot_id == robot.id).first()
    if not episode:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Episode not found")

    # Idempotent: a retried /complete call (e.g. the first response was lost)
    # just returns the already-finalized episode instead of re-mutating it.
    if episode.status in (EpisodeStatus.completed, EpisodeStatus.failed):
        return _to_list_item(episode, robot)

    episode.status = payload.status
    episode.num_frames = payload.num_frames
    episode.ended_at = payload.ended_at
    episode.success = payload.success
    db.add(episode)
    db.commit()
    db.refresh(episode)

    item = _to_list_item(episode, robot)
    await manager.broadcast(
        EpisodeFeedEvent(type="episode_completed", episode=item).model_dump(mode="json"),
        _can_view_factory(db, episode.robot_id, episode.org_id),
    )
    return item


def _can_view_factory(db: Session, robot_id: str, owner_org_id: str):
    """Computes the set of orgs allowed to see this robot's data once, so the
    websocket broadcast does O(1) membership checks instead of a DB query per
    connected client."""
    allowed_orgs = orgs_with_robot_access(db, robot_id, owner_org_id)

    def can_view(org_id: str, role: str) -> bool:
        return role == Role.superadmin.value or org_id in allowed_orgs

    return can_view


def _to_list_item(episode: Episode, robot: Optional[Robot] = None) -> EpisodeListItem:
    thumbnail_url = storage.presigned_get(episode.thumbnail_key) if episode.thumbnail_key else None
    return EpisodeListItem(
        id=episode.id,
        robot_id=episode.robot_id,
        robot_name=robot.name if robot else None,
        org_id=episode.org_id,
        task_name=episode.task_name,
        operator=episode.operator,
        status=episode.status,
        success=episode.success,
        num_frames=episode.num_frames,
        started_at=episode.started_at,
        ended_at=episode.ended_at,
        created_at=episode.created_at,
        thumbnail_url=thumbnail_url,
    )


# ---- user-facing browsing (authenticated via JWT, permission-filtered) ----

@router.get("", response_model=list[EpisodeListItem])
def list_episodes(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    robot_id: Optional[str] = None,
    task_name: Optional[str] = None,
    status_filter: Optional[EpisodeStatus] = Query(None, alias="status"),
    success: Optional[bool] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    ids = visible_robot_ids_for_org(db, user.org_id, user.role)
    q = db.query(Episode)
    if ids is not None:
        if not ids:
            return []
        q = q.filter(Episode.robot_id.in_(ids))
    if robot_id:
        q = q.filter(Episode.robot_id == robot_id)
    if task_name:
        q = q.filter(Episode.task_name.ilike(f"%{task_name}%"))
    if status_filter:
        q = q.filter(Episode.status == status_filter)
    if success is not None:
        q = q.filter(Episode.success == success)

    episodes = q.order_by(Episode.created_at.desc()).offset(offset).limit(limit).all()
    robots = {r.id: r for r in db.query(Robot).filter(Robot.id.in_({e.robot_id for e in episodes}))}
    return [_to_list_item(e, robots.get(e.robot_id)) for e in episodes]


@router.get("/{episode_id}", response_model=EpisodeDetailOut)
def get_episode(episode_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode or not user_can_view_episode(db, user, episode):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Episode not found")

    robot = db.query(Robot).filter(Robot.id == episode.robot_id).first()
    base = _to_list_item(episode, robot)
    return EpisodeDetailOut(
        **base.model_dump(),
        fps=episode.fps,
        action_dim=episode.action_dim,
        camera_names=episode.camera_names,
        tags=episode.tags,
        video_url=storage.presigned_get(episode.video_key) if episode.video_key else None,
        data_url=storage.presigned_get(episode.data_key) if episode.data_key else None,
    )


@router.get("/{episode_id}/actions")
def get_episode_actions(
    episode_id: str,
    max_points: int = Query(500, ge=1, le=5000),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Server-side parquet -> downsampled JSON, so the frontend can chart the
    action trajectory without shipping a parquet parser to the browser."""
    import pyarrow.parquet as pq

    episode = db.query(Episode).filter(Episode.id == episode_id).first()
    if not episode or not user_can_view_episode(db, user, episode):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Episode not found")
    if not episode.data_key:
        return {"columns": [], "rows": []}

    try:
        raw = storage.get_object_bytes(episode.data_key)
    except Exception:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Action data is not available in storage")

    table = pq.read_table(io.BytesIO(raw))
    df = table.to_pandas()

    step = max(1, len(df) // max_points)
    df = df.iloc[::step]

    # numpy scalar dtypes (int64/float64) aren't natively JSON-serializable;
    # round-tripping through a plain-Python-typed dict avoids relying on
    # FastAPI's encoder to do the right thing with numpy types.
    columns = list(df.columns)
    rows = [{col: (v.item() if hasattr(v, "item") else v) for col, v in row.items()} for row in df.to_dict(orient="records")]
    return {"columns": columns, "rows": rows}

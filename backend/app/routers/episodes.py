import io
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_robot, get_current_user, user_can_view_episode, visible_robot_ids_for_org
from app.models import Episode, EpisodeStatus, Robot, Role, User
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
def create_episode(payload: EpisodeCreate, db: Session = Depends(get_db), robot: Robot = Depends(get_current_robot)):
    episode = Episode(
        robot_id=robot.id,
        org_id=robot.org_id,
        task_name=payload.task_name,
        operator=payload.operator,
        fps=payload.fps,
        action_dim=payload.action_dim,
        camera_names=payload.camera_names,
        tags=payload.tags,
        started_at=payload.started_at,
        status=EpisodeStatus.uploading,
    )
    db.add(episode)
    db.commit()
    db.refresh(episode)

    upload_urls, keys = {}, {}
    for artifact in payload.artifacts:
        key = storage.build_key(robot.org_id, robot.id, episode.id, artifact.name)
        upload_urls[artifact.name] = storage.presigned_put(key, artifact.content_type)
        keys[artifact.name] = key

        if artifact.name.startswith("video"):
            episode.video_key = key
        elif artifact.name.startswith("data"):
            episode.data_key = key
        elif artifact.name.startswith("thumbnail"):
            episode.thumbnail_key = key

    db.add(episode)
    db.commit()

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

    episode.status = payload.status
    episode.num_frames = payload.num_frames
    episode.ended_at = payload.ended_at
    episode.success = payload.success
    db.add(episode)
    db.commit()
    db.refresh(episode)

    item = _to_list_item(episode, robot)

    async def _broadcast():
        def can_view(org_id: str, role: str) -> bool:
            return org_id == episode.org_id or role == Role.superadmin.value or _org_has_share(db, episode.robot_id, org_id)

        event = EpisodeFeedEvent(type="episode_completed", episode=item)
        await manager.broadcast(event.model_dump(mode="json"), can_view)

    await _broadcast()
    return item


def _org_has_share(db: Session, robot_id: str, org_id: str) -> bool:
    from app.models import RobotShare

    return db.query(RobotShare).filter(RobotShare.robot_id == robot_id, RobotShare.org_id == org_id).first() is not None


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
    limit: int = Query(50, le=200),
    offset: int = 0,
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
    max_points: int = Query(500, le=5000),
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

    raw = storage.get_object_bytes(episode.data_key)
    table = pq.read_table(io.BytesIO(raw))
    df = table.to_pandas()

    step = max(1, len(df) // max_points)
    df = df.iloc[::step]

    return {"columns": list(df.columns), "rows": df.to_dict(orient="records")}

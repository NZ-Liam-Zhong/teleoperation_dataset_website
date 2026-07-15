from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, EmailStr, Field

from app.models import EpisodeStatus, Role


# ---- auth ----

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: Role
    org_id: str
    org_name: str


class UserOut(BaseModel):
    id: str
    email: EmailStr
    role: Role
    org_id: str

    class Config:
        from_attributes = True


# ---- orgs / users ----

class OrgCreate(BaseModel):
    name: str


class OrgOut(BaseModel):
    id: str
    name: str
    created_at: datetime

    class Config:
        from_attributes = True


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: Role = Role.org_viewer


# ---- robots ----

class RobotCreate(BaseModel):
    name: str
    org_id: Optional[str] = None  # superadmin may create on behalf of another org


class RobotOut(BaseModel):
    id: str
    org_id: str
    name: str
    created_at: datetime

    class Config:
        from_attributes = True


class RobotCreatedOut(RobotOut):
    api_key: str  # returned once at creation time only


class RobotShareCreate(BaseModel):
    org_id: str


class RobotShareOut(BaseModel):
    id: str
    robot_id: str
    org_id: str

    class Config:
        from_attributes = True


# ---- episodes ----

ArtifactKind = Literal["video", "data", "thumbnail", "aux"]


class ArtifactSpec(BaseModel):
    name: str  # object filename, e.g. "video.mp4", "cam_wrist.mp4", "data.parquet"
    content_type: str
    kind: ArtifactKind  # explicit role, not inferred from `name` -- see episodes.py create_episode


class EpisodeCreate(BaseModel):
    task_name: str
    operator: Optional[str] = None
    fps: Optional[int] = None
    action_dim: Optional[int] = None
    camera_names: Optional[List[str]] = None
    tags: Optional[List[str]] = None
    started_at: Optional[datetime] = None
    artifacts: List[ArtifactSpec] = Field(min_length=1)
    # Idempotency token: if the robot retries this call (e.g. it never saw
    # the response) with the same client_episode_id, the existing episode is
    # returned instead of creating a duplicate. The SDK sends its per-recording
    # UUID here.
    client_episode_id: Optional[str] = None


class EpisodeCreatedOut(BaseModel):
    episode_id: str
    upload_urls: dict  # artifact name -> presigned PUT url
    keys: dict  # artifact name -> object storage key


class EpisodeCompleteRequest(BaseModel):
    num_frames: Optional[int] = None
    ended_at: Optional[datetime] = None
    success: Optional[bool] = None
    status: EpisodeStatus = EpisodeStatus.completed


class EpisodeListItem(BaseModel):
    id: str
    robot_id: str
    robot_name: Optional[str] = None
    org_id: str
    task_name: str
    operator: Optional[str]
    status: EpisodeStatus
    success: Optional[bool]
    num_frames: Optional[int]
    started_at: Optional[datetime]
    ended_at: Optional[datetime]
    created_at: datetime
    thumbnail_url: Optional[str] = None

    class Config:
        from_attributes = True


class EpisodeDetailOut(EpisodeListItem):
    fps: Optional[int]
    action_dim: Optional[int]
    camera_names: Optional[List[str]]
    tags: Optional[List[str]]
    video_url: Optional[str] = None
    data_url: Optional[str] = None


class EpisodeFeedEvent(BaseModel):
    type: str  # "episode_created" | "episode_completed"
    episode: EpisodeListItem

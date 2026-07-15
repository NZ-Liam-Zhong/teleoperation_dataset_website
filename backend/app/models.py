import enum
import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Enum, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship

from app.database import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


class Role(str, enum.Enum):
    superadmin = "superadmin"  # you / platform operator, sees everything
    org_admin = "org_admin"  # manages users/robots/shares within their own org
    org_viewer = "org_viewer"  # read-only access to episodes their org can see


class EpisodeStatus(str, enum.Enum):
    uploading = "uploading"
    completed = "completed"
    failed = "failed"


class Organization(Base):
    __tablename__ = "organizations"

    id = Column(String, primary_key=True, default=gen_uuid)
    name = Column(String, nullable=False, unique=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    users = relationship("User", back_populates="org")
    robots = relationship("Robot", back_populates="org")


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=gen_uuid)
    org_id = Column(String, ForeignKey("organizations.id"), nullable=False)
    email = Column(String, nullable=False, unique=True, index=True)
    hashed_password = Column(String, nullable=False)
    role = Column(Enum(Role), nullable=False, default=Role.org_viewer)
    created_at = Column(DateTime, default=datetime.utcnow)

    org = relationship("Organization", back_populates="users")


class Robot(Base):
    """A physical robot / teleoperation rig. Belongs to one owning org."""

    __tablename__ = "robots"

    id = Column(String, primary_key=True, default=gen_uuid)
    org_id = Column(String, ForeignKey("organizations.id"), nullable=False)
    name = Column(String, nullable=False)
    api_key_hash = Column(String, nullable=False, unique=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    org = relationship("Organization", back_populates="robots")
    episodes = relationship("Episode", back_populates="robot")

    __table_args__ = (UniqueConstraint("org_id", "name", name="uq_robot_org_name"),)


class RobotShare(Base):
    """Grants a non-owning org read access to a robot's episodes.

    This is the unit of cross-company permission: e.g. a robot operator org
    can share a specific robot's data stream with a client company org
    without exposing other robots/clients.
    """

    __tablename__ = "robot_shares"

    id = Column(String, primary_key=True, default=gen_uuid)
    robot_id = Column(String, ForeignKey("robots.id"), nullable=False)
    org_id = Column(String, ForeignKey("organizations.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (UniqueConstraint("robot_id", "org_id", name="uq_robot_share"),)


class Episode(Base):
    """One teleoperation trajectory: a sequence of (image, action) frames."""

    __tablename__ = "episodes"

    id = Column(String, primary_key=True, default=gen_uuid)
    robot_id = Column(String, ForeignKey("robots.id"), nullable=False)
    org_id = Column(String, ForeignKey("organizations.id"), nullable=False)  # denormalized owning org, for fast filtering

    # Client-generated idempotency token (e.g. the SDK's per-recording UUID).
    # If a robot retries POST /episodes after a lost response, the same
    # (robot_id, client_episode_id) resolves to the existing row instead of
    # creating an orphaned duplicate stuck in "uploading".
    client_episode_id = Column(String, nullable=True)

    task_name = Column(String, nullable=False)
    operator = Column(String, nullable=True)
    status = Column(Enum(EpisodeStatus), nullable=False, default=EpisodeStatus.uploading)
    success = Column(Boolean, nullable=True)

    fps = Column(Integer, nullable=True)
    num_frames = Column(Integer, nullable=True)
    action_dim = Column(Integer, nullable=True)
    camera_names = Column(JSON, nullable=True)  # list[str]
    tags = Column(JSON, nullable=True)  # list[str]

    video_key = Column(String, nullable=True)
    data_key = Column(String, nullable=True)
    thumbnail_key = Column(String, nullable=True)

    started_at = Column(DateTime, nullable=True)
    ended_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    robot = relationship("Robot", back_populates="episodes")

    __table_args__ = (UniqueConstraint("robot_id", "client_episode_id", name="uq_episode_robot_client_id"),)

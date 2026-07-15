from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Episode, Robot, RobotShare, Role, User
from app.security import decode_access_token, hash_api_key

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login", auto_error=False)


def get_current_user(token: Optional[str] = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    return user


def require_roles(*roles: Role):
    def _check(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user

    return _check


def get_current_robot(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(get_db),
) -> Robot:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing robot API key")
    raw_key = authorization.removeprefix("Bearer ").strip()
    key_hash = hash_api_key(raw_key)
    robot = db.query(Robot).filter(Robot.api_key_hash == key_hash).first()
    if not robot:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid robot API key")
    return robot


def orgs_with_robot_access(db: Session, robot_id: str, owner_org_id: str) -> set:
    """All org_ids that can view a robot's episodes: its owner org plus every
    org it has been explicitly shared with. Single source of truth for the
    "can org X see robot Y" question, used by the permission checks below and
    by the websocket broadcast filter."""
    shared = {s.org_id for s in db.query(RobotShare.org_id).filter(RobotShare.robot_id == robot_id)}
    return {owner_org_id} | shared


def org_can_view_robot(db: Session, org_id: str, role: Role, robot: Robot) -> bool:
    if role == Role.superadmin:
        return True
    return org_id in orgs_with_robot_access(db, robot.id, robot.org_id)


def user_can_view_robot(db: Session, user: User, robot: Robot) -> bool:
    return org_can_view_robot(db, user.org_id, user.role, robot)


def user_can_view_episode(db: Session, user: User, episode: Episode) -> bool:
    if user.role == Role.superadmin:
        return True
    return user.org_id in orgs_with_robot_access(db, episode.robot_id, episode.org_id)


def visible_robot_ids_for_org(db: Session, org_id: str, role: Role) -> Optional[list]:
    """Returns None if the org/role can see all robots (superadmin), else a list of robot ids."""
    if role == Role.superadmin:
        return None
    owned = [r.id for r in db.query(Robot.id).filter(Robot.org_id == org_id)]
    shared = [
        s.robot_id
        for s in db.query(RobotShare.robot_id).filter(RobotShare.org_id == org_id)
    ]
    return list(set(owned) | set(shared))

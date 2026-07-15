from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, visible_robot_ids_for_org
from app.models import Robot, RobotShare, Role, User
from app.schemas import RobotCreate, RobotCreatedOut, RobotOut, RobotShareCreate, RobotShareOut
from app.security import generate_api_key, hash_api_key

router = APIRouter(prefix="/robots", tags=["robots"])


@router.post("", response_model=RobotCreatedOut)
def create_robot(payload: RobotCreate, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role not in (Role.superadmin, Role.org_admin):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")

    org_id = payload.org_id if (payload.org_id and user.role == Role.superadmin) else user.org_id

    if db.query(Robot).filter(Robot.org_id == org_id, Robot.name == payload.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "A robot with this name already exists in the org")

    raw_key = generate_api_key()
    robot = Robot(org_id=org_id, name=payload.name, api_key_hash=hash_api_key(raw_key))
    db.add(robot)
    db.commit()
    db.refresh(robot)
    return RobotCreatedOut(id=robot.id, org_id=robot.org_id, name=robot.name, created_at=robot.created_at, api_key=raw_key)


@router.get("", response_model=list[RobotOut])
def list_robots(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    ids = visible_robot_ids_for_org(db, user.org_id, user.role)
    q = db.query(Robot)
    if ids is not None:
        q = q.filter(Robot.id.in_(ids))
    return q.order_by(Robot.created_at.desc()).all()


@router.post("/{robot_id}/shares", response_model=RobotShareOut)
def share_robot(
    robot_id: str,
    payload: RobotShareCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    robot = db.query(Robot).filter(Robot.id == robot_id).first()
    if not robot:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Robot not found")
    if user.role != Role.superadmin and not (user.role == Role.org_admin and user.org_id == robot.org_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owning org can share this robot")

    existing = (
        db.query(RobotShare)
        .filter(RobotShare.robot_id == robot_id, RobotShare.org_id == payload.org_id)
        .first()
    )
    if existing:
        return existing

    share = RobotShare(robot_id=robot_id, org_id=payload.org_id)
    db.add(share)
    db.commit()
    db.refresh(share)
    return share


@router.delete("/{robot_id}/shares/{org_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share(robot_id: str, org_id: str, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    robot = db.query(Robot).filter(Robot.id == robot_id).first()
    if not robot:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Robot not found")
    if user.role != Role.superadmin and not (user.role == Role.org_admin and user.org_id == robot.org_id):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the owning org can modify shares")

    db.query(RobotShare).filter(RobotShare.robot_id == robot_id, RobotShare.org_id == org_id).delete()
    db.commit()

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_roles
from app.models import Organization, Role, User
from app.schemas import OrgCreate, OrgOut, UserCreate, UserOut
from app.security import hash_password

router = APIRouter(prefix="/orgs", tags=["orgs"])


@router.post("", response_model=OrgOut)
def create_org(payload: OrgCreate, db: Session = Depends(get_db), _=Depends(require_roles(Role.superadmin))):
    if db.query(Organization).filter(Organization.name == payload.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Org name already exists")
    org = Organization(name=payload.name)
    db.add(org)
    db.commit()
    db.refresh(org)
    return org


@router.get("", response_model=list[OrgOut])
def list_orgs(db: Session = Depends(get_db), _=Depends(require_roles(Role.superadmin))):
    return db.query(Organization).order_by(Organization.name).all()


@router.post("/{org_id}/users", response_model=UserOut)
def create_user(
    org_id: str,
    payload: UserCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role == Role.superadmin:
        pass
    elif current_user.role == Role.org_admin and current_user.org_id == org_id:
        if payload.role == Role.superadmin:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Cannot create a superadmin")
    else:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")

    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Org not found")
    if db.query(User).filter(User.email == payload.email).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")

    user = User(org_id=org_id, email=payload.email, hashed_password=hash_password(payload.password), role=payload.role)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.get("/{org_id}/users", response_model=list[UserOut])
def list_users(
    org_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role != Role.superadmin and current_user.org_id != org_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
    return db.query(User).filter(User.org_id == org_id).all()

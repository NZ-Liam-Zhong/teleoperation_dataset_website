"""One-off script to bootstrap the first superadmin + a demo org/robot.

Usage:
    python -m app.seed
"""
import os

from app.database import Base, SessionLocal, engine
from app.models import Organization, Robot, Role, User
from app.security import generate_api_key, hash_api_key, hash_password
from app.storage import storage


def main():
    Base.metadata.create_all(bind=engine)
    storage.ensure_bucket()
    db = SessionLocal()
    try:
        admin_email = os.environ.get("SEED_ADMIN_EMAIL", "admin@example.com")
        admin_password = os.environ.get("SEED_ADMIN_PASSWORD", "admin1234")

        platform_org = db.query(Organization).filter(Organization.name == "Platform").first()
        if not platform_org:
            platform_org = Organization(name="Platform")
            db.add(platform_org)
            db.commit()
            db.refresh(platform_org)

        if not db.query(User).filter(User.email == admin_email).first():
            admin = User(
                org_id=platform_org.id,
                email=admin_email,
                hashed_password=hash_password(admin_password),
                role=Role.superadmin,
            )
            db.add(admin)
            db.commit()
            print(f"Created superadmin: {admin_email} / {admin_password}")
        else:
            print(f"Superadmin {admin_email} already exists")

        demo_org = db.query(Organization).filter(Organization.name == "Demo Robotics Co").first()
        if not demo_org:
            demo_org = Organization(name="Demo Robotics Co")
            db.add(demo_org)
            db.commit()
            db.refresh(demo_org)

        demo_robot = db.query(Robot).filter(Robot.org_id == demo_org.id, Robot.name == "arm-01").first()
        if not demo_robot:
            raw_key = generate_api_key()
            demo_robot = Robot(org_id=demo_org.id, name="arm-01", api_key_hash=hash_api_key(raw_key))
            db.add(demo_robot)
            db.commit()
            print(f"Created demo robot 'arm-01' in '{demo_org.name}'. API key: {raw_key}")
        else:
            print("Demo robot 'arm-01' already exists (API key not re-printed)")

    finally:
        db.close()


if __name__ == "__main__":
    main()

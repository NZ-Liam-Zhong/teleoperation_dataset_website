from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, engine
from app.routers import auth, episodes, orgs, robots, ws
from app.storage import storage

app = FastAPI(title="Teleoperation Dataset API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(orgs.router)
app.include_router(robots.router)
app.include_router(episodes.router)
app.include_router(ws.router)


@app.on_event("startup")
def on_startup():
    # MVP: create tables directly from models. Move to Alembic migrations
    # once the schema needs to evolve without dropping data in production.
    Base.metadata.create_all(bind=engine)
    storage.ensure_bucket()


@app.get("/health")
def health():
    return {"status": "ok"}

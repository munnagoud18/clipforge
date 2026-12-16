import logging
from contextlib import asynccontextmanager
from pathlib import Path

import sentry_sdk
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy import text

from app.api.routes import auth, billing, clips, projects
from app.core.config import get_settings
from app.core.db import Base, SessionLocal, engine
from app.core.events import get_redis
from app.core.storage import storage
import app.models  # noqa: F401

settings = get_settings()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("clipforge.api")

if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.1)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.local_mode or settings.database_url.startswith("sqlite"):
        if settings.database_url.startswith("sqlite:///"):
            db_file = Path(settings.database_url.replace("sqlite:///", "", 1))
            db_file.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(bind=engine)
    try:
        storage.ensure_bucket()
    except Exception as exc:
        logger.warning("Could not verify storage on startup: %s", exc)
    yield


app = FastAPI(
    title="ClipForge API",
    version="1.0.0",
    description="AI-powered long-to-short viral video clipping API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(projects.router)
app.include_router(clips.router)
app.include_router(billing.router)


@app.put("/api/local-storage/{key:path}")
async def local_storage_put(key: str, request: Request):
    if not settings.local_mode:
        raise HTTPException(status_code=404, detail="Not found")
    dest = storage._local_path(key)
    dest.parent.mkdir(parents=True, exist_ok=True)
    body = await request.body()
    dest.write_bytes(body)
    return {"stored": key, "size": len(body)}


@app.api_route("/api/local-storage/{key:path}", methods=["GET", "HEAD"])
def local_storage_get(key: str, filename: str | None = Query(default=None)):
    if not settings.local_mode:
        raise HTTPException(status_code=404, detail="Not found")
    src = storage._local_path(key)
    if not src.exists():
        raise HTTPException(status_code=404, detail="File not found")
    headers = {}
    if filename:
        headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    return FileResponse(path=str(src), media_type="video/mp4", headers=headers)


@app.get("/health")
def health():
    db_ok = False
    redis_ok = settings.local_mode
    try:
        db = SessionLocal()
        db.execute(text("SELECT 1"))
        db.close()
        db_ok = True
    except Exception:
        pass
    if not settings.local_mode:
        try:
            get_redis().ping()
            redis_ok = True
        except Exception:
            pass

    return {
        "status": "ok" if (db_ok and redis_ok) else "degraded",
        "mode": "local" if settings.local_mode else "distributed",
        "postgres": db_ok,
        "redis": redis_ok,
    }

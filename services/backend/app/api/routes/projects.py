import asyncio
import json
import uuid
from pathlib import Path

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import check_user_quota, get_current_user
from app.core.config import get_settings
from app.core.db import SessionLocal, get_db
from app.core.events import channel_name, subscribe_local_events, unsubscribe_local_events
from app.core.rate_limit import rate_limit
from app.core.security import ALLOWED_VIDEO_EXTENSIONS, ALLOWED_VIDEO_MIME_PREFIXES, UnsafeURLError, decode_access_token, validate_external_media_url
from app.core.storage import storage
from app.models import AnalyticsEvent, Clip, Job, Project, User
from app.schemas import (
    BatchCreateProjectRequest,
    CreateProjectRequest,
    PresignedUploadRequest,
    PresignedUploadResponse,
    ProjectOut,
    ProjectSummaryOut,
    ValidateUrlRequest,
    VideoMetadataResponse,
)
from app.services.metadata import MediaInputError, fetch_video_metadata
from app.workers.pipeline import dispatch_task, download_task, transcribe_task

router = APIRouter(prefix="/api", tags=["projects"])
settings = get_settings()


def _attach_signed_clip_urls(project: Project) -> Project:
    for clip in project.clips:
        if clip.status == "ready" and clip.output_s3_key:
            clip.output_url = storage.generate_presigned_get(clip.output_s3_key, expires_in=3600)
    return project


@router.post(
    "/projects/validate-url",
    response_model=VideoMetadataResponse,
    dependencies=[Depends(rate_limit("validate_url", 20, 60))],
)
def validate_url(body: ValidateUrlRequest):
    try:
        meta = fetch_video_metadata(body.url)
        return VideoMetadataResponse(**meta)
    except MediaInputError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/uploads/presign",
    response_model=PresignedUploadResponse,
    dependencies=[Depends(rate_limit("upload_presign", 15, 60))],
)
def presign_upload(
    body: PresignedUploadRequest,
    user: User = Depends(get_current_user),
):
    check_user_quota(user)
    if body.file_size_bytes > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum size of {settings.max_upload_bytes // (1024 ** 3)} GB.",
        )

    ext = Path(body.filename).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}",
        )
    if not body.content_type.lower().startswith(ALLOWED_VIDEO_MIME_PREFIXES):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid video MIME type.")

    s3_key = f"uploads/{user.id}/{uuid.uuid4()}{ext}"
    upload_url = storage.generate_presigned_put(s3_key, content_type=body.content_type, expires_in=3600)
    return PresignedUploadResponse(upload_url=upload_url, s3_key=s3_key, expires_in=3600)


def _enqueue_project(db: Session, user: User, body: CreateProjectRequest) -> Project:
    if not body.tos_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must confirm you own the content or have permission to repurpose it.",
        )

    if not body.url and not body.source_s3_key:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Provide either a video URL or an uploaded file.")

    source_type = "upload" if body.source_s3_key else "url"
    clean_url = None
    if body.url:
        try:
            clean_url = validate_external_media_url(body.url)
        except UnsafeURLError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    if body.duration and body.duration > settings.max_source_duration_seconds:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Video duration exceeds maximum allowed limit.",
        )

    opts = body.options.model_dump()

    proj = Project(
        user_id=user.id,
        source_url=clean_url,
        source_type=source_type,
        source_s3_key=body.source_s3_key,
        title=body.title or "Untitled Video",
        duration=float(body.duration or 0.0),
        thumbnail=body.thumbnail,
        channel=body.channel,
        status="queued",
        current_stage="queued",
        progress=5,
        options=opts,
        tos_accepted=True,
    )
    db.add(proj)
    db.flush()

    for jtype in ("download", "transcribe", "analyze", "render"):
        db.add(Job(project_id=proj.id, type=jtype, status="pending", progress=0, logs=[]))

    db.add(
        AnalyticsEvent(
            user_id=user.id,
            event_name="project_created",
            metadata_json={"project_id": proj.id, "source_type": source_type},
        )
    )
    db.commit()
    db.refresh(proj)

    dispatch_task(download_task, proj.id)
    return proj


@router.post(
    "/projects",
    response_model=ProjectOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("create_project", 15, 60))],
)
def create_project(
    body: CreateProjectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_user_quota(user)
    return _enqueue_project(db, user, body)


@router.post(
    "/projects/batch",
    response_model=list[ProjectOut],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("batch_project", 5, 60))],
)
def create_batch_projects(
    body: BatchCreateProjectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    check_user_quota(user)

    created: list[Project] = []
    for url in body.urls:
        single = CreateProjectRequest(url=url, tos_accepted=body.tos_accepted, options=body.options)
        created.append(_enqueue_project(db, user, single))
    return created


@router.get("/projects", response_model=list[ProjectSummaryOut])
def list_projects(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.query(Project).filter(Project.user_id == user.id).order_by(Project.created_at.desc()).all()
    summaries: list[ProjectSummaryOut] = []
    for p in rows:
        clip_count = db.query(Clip).filter(Clip.project_id == p.id).count()
        summaries.append(
            ProjectSummaryOut(
                id=p.id,
                source_url=p.source_url,
                source_type=p.source_type,
                title=p.title,
                channel=p.channel,
                duration=p.duration,
                thumbnail=p.thumbnail,
                status=p.status,
                current_stage=p.current_stage,
                progress=p.progress,
                share_token=p.share_token,
                clip_count=clip_count,
                created_at=p.created_at,
            )
        )
    return summaries


@router.get("/projects/share/{share_token}", response_model=ProjectOut)
def get_shared_project(share_token: str, db: Session = Depends(get_db)):
    proj = db.query(Project).filter(Project.share_token == share_token).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Shared project not found.")
    return _attach_signed_clip_urls(proj)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return _attach_signed_clip_urls(proj)


@router.post("/projects/{project_id}/retry", response_model=ProjectOut)
def retry_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")

    proj.status = "processing"
    proj.error_message = None
    if proj.source_s3_key:
        proj.current_stage = "transcribing"
        proj.progress = 25
        db.commit()
        dispatch_task(transcribe_task, proj.id)
    else:
        proj.current_stage = "downloading"
        proj.progress = 10
        db.commit()
        dispatch_task(download_task, proj.id)

    db.refresh(proj)
    return _attach_signed_clip_urls(proj)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user.id).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")

    if proj.source_s3_key:
        try:
            storage.delete_object(proj.source_s3_key)
        except Exception:
            pass
    for clip in proj.clips:
        if clip.output_s3_key:
            try:
                storage.delete_object(clip.output_s3_key)
            except Exception:
                pass
    db.delete(proj)
    db.commit()


@router.get("/projects/{project_id}/events")
async def project_events_sse(
    project_id: str,
    token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
):
    raw_token = None
    if authorization and authorization.lower().startswith("bearer "):
        raw_token = authorization.split(" ", 1)[1].strip()
    elif token:
        raw_token = token.strip()

    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    try:
        user_id = decode_access_token(raw_token).get("sub")
        if not user_id:
            raise ValueError("Missing subject")
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token.") from exc

    # Close the DB session immediately before opening the long-lived SSE stream
    with SessionLocal() as db:
        proj = db.query(Project).filter(Project.id == project_id, Project.user_id == user_id).first()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found.")
        proj_status = proj.status
        initial_snapshot = {
            "type": "snapshot",
            "project_id": proj.id,
            "stage": proj.current_stage,
            "progress": proj.progress,
            "status": proj.status,
            "error": proj.error_message,
            "message": f"Current stage: {proj.current_stage}",
        }

    async def event_stream():
        yield f"data: {json.dumps(initial_snapshot)}\n\n"
        if proj_status in ("completed", "failed"):
            return

        if settings.local_mode:
            sub = subscribe_local_events(project_id)
            _, queue = sub
            try:
                while True:
                    try:
                        data_str = await asyncio.wait_for(queue.get(), timeout=15.0)
                        yield f"data: {data_str}\n\n"
                        parsed = json.loads(data_str)
                        if parsed.get("type") in ("project_completed", "project_failed"):
                            break
                    except asyncio.TimeoutError:
                        yield ": keepalive\n\n"
            finally:
                unsubscribe_local_events(project_id, sub)
            return

        r = aioredis.from_url(settings.redis_url, decode_responses=True)
        pubsub = r.pubsub()
        await pubsub.subscribe(channel_name(project_id))
        try:
            while True:
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=15.0)
                if msg and msg.get("data"):
                    data_str = msg["data"]
                    yield f"data: {data_str}\n\n"
                    try:
                        parsed = json.loads(data_str)
                        if parsed.get("type") in ("project_completed", "project_failed"):
                            break
                    except Exception:
                        pass
                else:
                    yield ": keepalive\n\n"
                    await asyncio.sleep(0.2)
        finally:
            await pubsub.unsubscribe(channel_name(project_id))
            await pubsub.close()
            await r.close()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.db import get_db
from app.core.rate_limit import rate_limit
from app.core.storage import storage
from app.models import Clip, Project, Transcript, User
from app.schemas import (
    ClipOut,
    MergeClipsRequest,
    RegenerateCopyRequest,
    SplitClipRequest,
    UpdateClipRequest,
)
from app.services.llm import regenerate_clip_copy
from app.workers.pipeline import dispatch_task, render_clip_task

router = APIRouter(prefix="/api/clips", tags=["clips"])


def _get_owned_clip(db: Session, clip_id: str, user_id: str) -> tuple[Clip, Project]:
    clip = db.get(Clip, clip_id)
    if not clip:
        raise HTTPException(status_code=404, detail="Clip not found.")
    proj = db.get(Project, clip.project_id)
    if not proj or proj.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access this clip.")
    return clip, proj


def _attach_signed_url(clip: Clip) -> Clip:
    if clip.status == "ready" and clip.output_s3_key:
        clip.output_url = storage.generate_presigned_get(clip.output_s3_key, expires_in=3600)
    return clip


@router.get("/{clip_id}", response_model=ClipOut)
def get_clip(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, _ = _get_owned_clip(db, clip_id, user.id)
    return _attach_signed_url(clip)


@router.patch("/{clip_id}", response_model=ClipOut)
def update_clip(
    clip_id: str,
    body: UpdateClipRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, proj = _get_owned_clip(db, clip_id, user.id)

    new_start = body.start if body.start is not None else clip.start
    new_end = body.end if body.end is not None else clip.end
    if new_end <= new_start + 1.0:
        raise HTTPException(status_code=400, detail="Clip end must be at least 1 second after start.")
    if proj.duration > 0 and new_end > proj.duration + 0.5:
        new_end = proj.duration

    clip.start = round(new_start, 2)
    clip.end = round(new_end, 2)
    if body.title is not None:
        clip.title = body.title.strip()
    if body.hook is not None:
        clip.hook = body.hook.strip()
    if body.suggested_caption is not None:
        clip.suggested_caption = body.suggested_caption.strip()
    if body.hashtags is not None:
        clip.hashtags = [f"#{t.strip().lstrip('#')}" for t in body.hashtags if t.strip()]
    if body.caption_style is not None:
        clip.caption_style = body.caption_style.model_dump()
    if body.caption_overrides is not None:
        clip.caption_overrides = body.caption_overrides
    if body.render_options is not None:
        merged = dict(clip.render_options or {})
        merged.update(body.render_options)
        clip.render_options = merged

    db.commit()
    db.refresh(clip)
    return _attach_signed_url(clip)


@router.post("/{clip_id}/render", response_model=ClipOut)
def trigger_rerender(
    clip_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, _ = _get_owned_clip(db, clip_id, user.id)
    clip.status = "rendering"
    clip.error_message = None
    db.commit()
    db.refresh(clip)
    dispatch_task(render_clip_task, clip.id, True)
    return _attach_signed_url(clip)


@router.get("/{clip_id}/download")
def download_clip(
    clip_id: str,
    redirect: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, _ = _get_owned_clip(db, clip_id, user.id)
    if not clip.output_s3_key or clip.status != "ready":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Clip is not ready for download yet.")

    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", clip.title).strip("_") or "clipforge_clip"
    filename = f"{safe_name[:50]}.mp4"
    signed_url = storage.generate_presigned_get(clip.output_s3_key, expires_in=3600, filename=filename)
    if redirect:
        return RedirectResponse(url=signed_url, status_code=302)
    return {"download_url": signed_url, "filename": filename, "expires_in": 3600}


@router.post(
    "/{clip_id}/regenerate-copy",
    response_model=ClipOut,
    dependencies=[Depends(rate_limit("regen_copy", 20, 60))],
)
def regenerate_copy(
    clip_id: str,
    body: RegenerateCopyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, proj = _get_owned_clip(db, clip_id, user.id)
    transcript = db.query(Transcript).filter(Transcript.project_id == proj.id).first()
    if not transcript:
        raise HTTPException(status_code=404, detail="Transcript not found.")

    snippet = " ".join(
        seg["text"]
        for seg in transcript.segments
        if float(seg["end"]) >= clip.start and float(seg["start"]) <= clip.end
    )
    regen = regenerate_clip_copy(snippet or clip.title, proj.title, tone=body.tone or "punchy")
    clip.title = regen.title
    clip.hook = regen.hook_text
    clip.hashtags = [f"#{t.lstrip('#')}" for t in regen.suggested_hashtags]
    clip.suggested_caption = regen.suggested_caption
    db.commit()
    db.refresh(clip)
    return _attach_signed_url(clip)


@router.post("/{clip_id}/merge", response_model=ClipOut)
def merge_clips(
    clip_id: str,
    body: MergeClipsRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip1, proj = _get_owned_clip(db, clip_id, user.id)
    clip2, proj2 = _get_owned_clip(db, body.second_clip_id, user.id)
    if proj.id != proj2.id or clip1.id == clip2.id:
        raise HTTPException(status_code=400, detail="Can only merge two distinct clips from the same project.")

    new_start = min(clip1.start, clip2.start)
    new_end = max(clip1.end, clip2.end)
    if (new_end - new_start) > 180:
        raise HTTPException(status_code=400, detail="Merged clip cannot exceed 180 seconds.")

    clip1.start = new_start
    clip1.end = new_end
    clip1.title = f"{clip1.title} (Merged)"[:255]
    clip1.status = "rendering"
    db.delete(clip2)
    db.commit()
    db.refresh(clip1)
    dispatch_task(render_clip_task, clip1.id, True)
    return clip1


@router.post("/{clip_id}/split", response_model=list[ClipOut])
def split_clip(
    clip_id: str,
    body: SplitClipRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    clip, _ = _get_owned_clip(db, clip_id, user.id)
    if body.split_at <= clip.start + 3.0 or body.split_at >= clip.end - 3.0:
        raise HTTPException(status_code=400, detail="Split timestamp must leave at least 3 seconds on both halves.")

    orig_end = clip.end
    clip.end = round(body.split_at, 2)
    clip.title = f"{clip.title} (Part 1)"[:255]
    clip.status = "rendering"

    part2 = Clip(
        project_id=clip.project_id,
        start=round(body.split_at, 2),
        end=orig_end,
        title=f"{clip.title.replace(' (Part 1)', '')} (Part 2)"[:255],
        hook=clip.hook,
        score=clip.score,
        score_breakdown=clip.score_breakdown,
        reasoning=clip.reasoning,
        hashtags=clip.hashtags,
        suggested_caption=clip.suggested_caption,
        caption_style=clip.caption_style,
        render_options=clip.render_options,
        status="rendering",
        order_index=clip.order_index + 1,
    )
    db.add(part2)
    db.commit()
    db.refresh(clip)
    db.refresh(part2)

    dispatch_task(render_clip_task, clip.id, True)
    dispatch_task(render_clip_task, part2.id, True)
    return [clip, part2]

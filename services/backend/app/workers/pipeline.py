import logging
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import yt_dlp
from celery import chord
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.events import publish_project_event
from app.core.security import normalize_url_for_cache, validate_external_media_url
from app.core.storage import storage
from app.models import AnalyticsEvent, Clip, Job, Project, Transcript, TranscriptCache, User
from app.services.ffmpeg_builder import build_clip_ffmpeg_command
from app.services.llm import detect_viral_clips
from app.services.metadata import _translate_ytdlp_error
from app.services.notifications import send_completion_email, send_completion_webhook
from app.services.scene_audio import detect_audio_peaks, detect_scene_cuts, select_candidate_windows
from app.services.transcription import extract_wav_16k, transcribe_audio, transcribe_audio_windows
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
settings = get_settings()
_local_executor = ThreadPoolExecutor(max_workers=3)


def dispatch_task(task_fn, *args) -> None:
    """Run via Celery queue in distributed mode or ThreadPoolExecutor in local standalone mode."""
    if settings.local_mode:
        _local_executor.submit(task_fn, *args)
    else:
        task_fn.delay(*args)


def _upsert_job(
    db: Session,
    project_id: str,
    job_type: str,
    status: str,
    progress: int,
    log_msg: str,
    task_id: str | None = None,
    error: str | None = None,
) -> Job:
    job = db.query(Job).filter(Job.project_id == project_id, Job.type == job_type).first()
    if job is None:
        job = Job(project_id=project_id, type=job_type, logs=[])
        db.add(job)
    job.status = status
    job.progress = progress
    if task_id:
        job.celery_task_id = task_id
    if status == "running" and job.attempts == 0:
        job.attempts = 1
    elif status == "retrying":
        job.attempts += 1
    if error:
        job.error = error
    logs = list(job.logs or [])
    logs.append({"ts": datetime.now(timezone.utc).isoformat(), "msg": log_msg})
    job.logs = logs[-50:]
    db.commit()
    return job


def _update_project(
    db: Session,
    project_id: str,
    *,
    status: str | None = None,
    stage: str | None = None,
    progress: int | None = None,
    error_message: str | None = None,
    event_type: str = "progress",
    message: str = "",
) -> Project | None:
    proj = db.get(Project, project_id)
    if proj is None:
        return None
    if status is not None:
        proj.status = status
    if stage is not None:
        proj.current_stage = stage
    if progress is not None:
        proj.progress = progress
    if error_message is not None:
        proj.error_message = error_message
    db.commit()
    publish_project_event(
        project_id=project_id,
        event_type=event_type,
        stage=proj.current_stage,
        progress=proj.progress,
        message=message or f"Stage: {proj.current_stage}",
        extra={"status": proj.status, "error": proj.error_message},
    )
    return proj


def _probe_duration(video_path: Path) -> float:
    try:
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        return float((res.stdout or "0").strip() or 0.0)
    except Exception:
        return 0.0


def _fail_project(db: Session, project_id: str, job_type: str, err: str) -> None:
    _upsert_job(db, project_id, job_type, "failed", 0, f"Failed: {err}", error=err)
    proj = _update_project(
        db,
        project_id,
        status="failed",
        stage="failed",
        progress=0,
        error_message=err,
        event_type="project_failed",
        message=err,
    )
    if proj:
        user = db.get(User, proj.user_id)
        if user:
            share_url = f"{settings.next_public_app_url}/projects/{proj.id}"
            send_completion_webhook(user.webhook_url, proj.id, "failed", proj.title, share_url, 0)
            send_completion_email(user.email, user.email_notifications, proj.title, share_url, 0, "failed")


def _cleanup_dir(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def _resolve_ytdlp_video_stream_url(
    source_url: str,
    max_h: int = 720,
    player_clients: list[str] | None = None,
) -> tuple[str, str | None]:
    clean_url = validate_external_media_url(source_url)
    opts: dict[str, Any] = {
        "format": (
            f"bestvideo[height<={max_h}][fps<=30][ext=mp4]/"
            f"bestvideo[height<={max_h}][ext=mp4]/"
            f"best[height<={max_h}][ext=mp4]/best"
        ),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "source_address": "0.0.0.0",
        "js_runtimes": {"node": {}},
        "remote_components": ["ejs:github"],
    }
    if player_clients:
        opts["extractor_args"] = {"youtube": {"player_client": player_clients}}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(clean_url, download=False)
        if info and info.get("url"):
            ua = (info.get("http_headers") or {}).get("User-Agent")
            return str(info["url"]), ua
    raise RuntimeError("Could not resolve video stream URL for clip rendering.")


def _download_ytdlp_video_segment(source_url: str, start: float, end: float, work_dir: Path, max_h: int = 720) -> Path:
    """Fallback slice downloader using yt-dlp download_ranges when direct FFmpeg HTTP seek is rejected."""
    from yt_dlp.utils import download_range_func

    clean_url = validate_external_media_url(source_url)
    opts: dict[str, Any] = {
        "format": (
            f"bestvideo[height<={max_h}][fps<=30][ext=mp4]/"
            f"bestvideo[height<={max_h}][ext=mp4]/"
            f"best[height<={max_h}][ext=mp4]/best"
        ),
        "outtmpl": str(work_dir / "seg.%(ext)s"),
        "download_ranges": download_range_func(None, [(max(0.0, start), end)]),
        "force_keyframes_at_cuts": True,
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "source_address": "0.0.0.0",
        "js_runtimes": {"node": {}},
        "remote_components": ["ejs:github"],
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([clean_url])
    for cand in work_dir.glob("seg.*"):
        if not cand.name.endswith(".part"):
            return cand
    raise RuntimeError("yt-dlp segment download did not produce a video file.")


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def download_task(self, project_id: str) -> str:
    work_dir = Path(settings.temp_work_dir) / f"{project_id}_download"
    shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    next_stage_ready = False
    try:
        proj = db.get(Project, project_id)
        if not proj:
            return "missing"

        # Idempotent guard if source already stored in S3/local storage
        if proj.source_s3_key:
            try:
                storage.head_object(proj.source_s3_key)
                _upsert_job(db, project_id, "download", "completed", 100, "Source verified in storage.", self.request.id)
                _update_project(db, project_id, status="processing", stage="transcribing", progress=25, message="Source ready. Starting transcription...")
                next_stage_ready = True
                return "already_uploaded"
            except Exception:
                pass

        if not proj.source_url:
            raise RuntimeError("Project has neither source_url nor uploaded source_s3_key.")

        _upsert_job(db, project_id, "download", "running", 10, f"Downloading {proj.source_url}", self.request.id)
        _update_project(db, project_id, status="processing", stage="downloading", progress=10, message="Starting video download...")

        clean_url = validate_external_media_url(proj.source_url)
        dest_template = str(work_dir / "source.%(ext)s")
        local_video: Path | None = None
        last_emit = [0.0]
        max_dl_pct = [10]

        def _ydl_progress_hook(d: dict[str, Any]) -> None:
            now = time.time()
            if d.get("status") == "downloading" and (now - last_emit[0]) >= 1.2:
                last_emit[0] = now
                downloaded = float(d.get("downloaded_bytes") or 0)
                total = float(d.get("total_bytes") or d.get("total_bytes_estimate") or 0)
                speed = float(d.get("speed") or 0)
                if total > 0:
                    frac = min(1.0, downloaded / total)
                    pct = max(max_dl_pct[0], 10 + int(frac * 14))  # monotonic 10% -> 24%
                    max_dl_pct[0] = pct
                    mb_done = downloaded / (1024 * 1024)
                    mb_tot = total / (1024 * 1024)
                    spd_mb = speed / (1024 * 1024)
                    msg = f"Downloading stream... {int(frac * 100)}% ({mb_done:.0f}/{mb_tot:.0f} MB @ {spd_mb:.1f} MB/s)"
                else:
                    pct = max(max_dl_pct[0], 15)
                    msg = f"Downloading stream... {downloaded / (1024 * 1024):.0f} MB"
                _update_project(db, project_id, status="processing", stage="downloading", progress=pct, message=msg)
            elif d.get("status") == "finished":
                _update_project(db, project_id, status="processing", stage="downloading", progress=24, message="Finalizing downloaded video stream...")

        target_res = (proj.options or {}).get("resolution", "1080p")
        max_h = 720 if (target_res == "720p" or (proj.duration and proj.duration > 300)) else 1080
        is_audio_first = any(h in clean_url.lower() for h in ("youtube.com", "youtu.be"))
        fmt_expr = (
            "bestaudio[ext=m4a]/bestaudio"
            if is_audio_first
            else (
                f"bestvideo[height<={max_h}][fps<=30][ext=mp4]+bestaudio[ext=m4a]/"
                f"bestvideo[height<={max_h}][ext=mp4]+bestaudio[ext=m4a]/"
                f"best[height<={max_h}][ext=mp4]/best"
            )
        )
        ydl_opts = {
            "format": fmt_expr,
            "outtmpl": dest_template,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "source_address": "0.0.0.0",
            "js_runtimes": {"node": {}},
            "remote_components": ["ejs:github"],
            "concurrent_fragment_downloads": 8,
            "retries": 6,
            "fragment_retries": 6,
            "progress_hooks": [_ydl_progress_hook],
        }
        if not is_audio_first:
            ydl_opts["merge_output_format"] = "mp4"

        try:
            info = None
            last_ydl_exc: Exception | None = None
            for attempt_clients in (None, ["android_vr", "web"]):
                attempt_opts = dict(ydl_opts)
                if attempt_clients:
                    attempt_opts["extractor_args"] = {"youtube": {"player_client": attempt_clients}}
                try:
                    with yt_dlp.YoutubeDL(attempt_opts) as ydl:
                        info = ydl.extract_info(clean_url, download=True)
                    last_ydl_exc = None
                    break
                except Exception as exc_try:
                    last_ydl_exc = exc_try
                    err_low = str(exc_try).lower()
                    if "getaddrinfo" not in err_low and "failed to resolve" not in err_low and "403" not in err_low:
                        raise
            if last_ydl_exc is not None:
                raise last_ydl_exc

            if info:
                proj.title = proj.title if proj.title != "Untitled Video" else (info.get("title") or proj.title)
                proj.thumbnail = proj.thumbnail or info.get("thumbnail")
                proj.channel = proj.channel or info.get("uploader") or info.get("channel")
                if info.get("duration"):
                    proj.duration = float(info["duration"])
            merged_mp4 = work_dir / "source.mp4"
            if merged_mp4.exists():
                local_video = merged_mp4
            else:
                candidates = [c for c in work_dir.glob("source.*") if not c.name.endswith(".part")]
                if candidates:
                    local_video = candidates[0]
        except Exception as ydl_exc:
            if any(clean_url.lower().split("?")[0].endswith(ext) for ext in (".mp4", ".mov", ".mkv", ".webm", ".m4v")):
                local_video = work_dir / "source.mp4"
                with httpx.stream("GET", clean_url, follow_redirects=True, timeout=120.0) as resp:
                    resp.raise_for_status()
                    with open(local_video, "wb") as f:
                        for chunk in resp.iter_bytes(chunk_size=1024 * 1024):
                            f.write(chunk)
            else:
                raise RuntimeError(_translate_ytdlp_error(str(ydl_exc))) from ydl_exc

        if not local_video or not local_video.exists():
            raise RuntimeError("Download completed but media file was not found.")

        if proj.duration <= 0:
            proj.duration = _probe_duration(local_video)

        if proj.duration > settings.max_source_duration_seconds:
            raise RuntimeError("Source video exceeds the maximum allowed duration.")

        is_audio_only = local_video.suffix.lower() in (".m4a", ".webm", ".opus", ".mp3", ".aac") and is_audio_first
        if is_audio_only:
            s3_key = f"sources/{project_id}/audio{local_video.suffix}"
            storage.upload_file(local_video, s3_key, content_type="audio/mp4")
        else:
            s3_key = f"sources/{project_id}/source{local_video.suffix or '.mp4'}"
            storage.upload_file(local_video, s3_key, content_type="video/mp4")
        proj.source_s3_key = s3_key
        db.commit()

        _upsert_job(db, project_id, "download", "completed", 100, "Source downloaded and stored.", self.request.id)
        _update_project(db, project_id, stage="transcribing", progress=25, message="Download complete. Transcribing audio...")
        next_stage_ready = True
        return s3_key
    except Exception as exc:
        logger.exception("download_task failed for %s", project_id)
        _fail_project(db, project_id, "download", str(exc))
        return "failed"
    finally:
        _cleanup_dir(work_dir)
        db.close()
        if next_stage_ready:
            dispatch_task(transcribe_task, project_id)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=15)
def transcribe_task(self, project_id: str) -> str:
    work_dir = Path(settings.temp_work_dir) / f"{project_id}_transcribe"
    shutil.rmtree(work_dir, ignore_errors=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    next_stage_ready = False
    try:
        proj = db.get(Project, project_id)
        if not proj or not proj.source_s3_key:
            raise RuntimeError("Project or source video missing for transcription.")

        # Idempotent guard if transcript already created
        existing = db.query(Transcript).filter(Transcript.project_id == project_id).first()
        if existing:
            _upsert_job(db, project_id, "transcribe", "completed", 100, "Transcript already present.", self.request.id)
            _update_project(db, project_id, stage="analyzing", progress=55, message="Analyzing transcript for viral moments...")
            next_stage_ready = True
            return "cached_project"

        _upsert_job(db, project_id, "transcribe", "running", 15, "Checking transcript cache...", self.request.id)
        _update_project(db, project_id, stage="transcribing", progress=30, message="Transcribing speech with word timestamps...")

        lang = (proj.options or {}).get("language", "auto")
        if proj.source_url:
            _, url_hash = normalize_url_for_cache(proj.source_url)
            cached = db.query(TranscriptCache).filter(TranscriptCache.url_hash == url_hash).first()
            if cached and (lang == "auto" or cached.language == lang):
                t_row = Transcript(
                    project_id=project_id,
                    language=cached.language,
                    full_text=cached.full_text,
                    segments=cached.segments,
                    scene_cuts=cached.scene_cuts,
                    audio_peaks=cached.audio_peaks,
                )
                db.add(t_row)
                if proj.duration <= 0 and cached.duration > 0:
                    proj.duration = cached.duration
                db.commit()
                _upsert_job(db, project_id, "transcribe", "completed", 100, "Transcript loaded from URL cache.", self.request.id)
                _update_project(db, project_id, stage="analyzing", progress=55, message="Transcript ready (cached). Finding viral clips...")
                next_stage_ready = True
                return "cache_hit"

        if settings.local_mode:
            local_video = storage._local_path(proj.source_s3_key)
        else:
            local_video = work_dir / "source.mp4"
            storage.download_file(proj.source_s3_key, local_video)

        if proj.duration <= 0:
            proj.duration = _probe_duration(local_video)
            db.commit()

        wav_path = extract_wav_16k(local_video, work_dir / "audio_16k.wav")
        _update_project(db, project_id, stage="transcribing", progress=32, message="Scanning audio energy & transcribing key moments...")

        audio_peaks = detect_audio_peaks(wav_path)
        total_dur = max(1.0, float(proj.duration or 0.0))

        has_llm_key = bool(
            (settings.llm_provider == "openai" and settings.openai_api_key)
            or (settings.llm_provider == "anthropic" and settings.anthropic_api_key)
        )

        if total_dur > 300 and settings.stt_provider == "faster-whisper":
            num_req = int((proj.options or {}).get("num_clips", 5))
            num_win = min(6, max(4, num_req))
            windows = select_candidate_windows(wav_path, total_dur, num_windows=num_win, window_sec=60.0)

            def _win_progress(done_idx: int, tot_win: int) -> None:
                pct = 32 + int((done_idx / max(1, tot_win)) * 18)
                _update_project(
                    db,
                    project_id,
                    stage="transcribing",
                    progress=pct,
                    message=f"Transcribing peak segment {done_idx}/{tot_win}...",
                )

            stt = transcribe_audio_windows(wav_path, windows, language=lang, progress_cb=_win_progress)
            if has_llm_key:
                _update_project(db, project_id, stage="transcribing", progress=52, message="Detecting scene cuts in peak windows...")
                scene_cuts = detect_scene_cuts(local_video, windows=windows)
            else:
                scene_cuts = []
        else:
            last_stt_emit = [0.0]

            def _stt_progress(sec_done: float) -> None:
                now = time.time()
                if (now - last_stt_emit[0]) >= 2.5:
                    last_stt_emit[0] = now
                    frac = min(1.0, sec_done / total_dur)
                    pct = 32 + int(frac * 18)
                    m_done, s_done = divmod(int(sec_done), 60)
                    m_tot, s_tot = divmod(int(total_dur), 60)
                    _update_project(
                        db,
                        project_id,
                        stage="transcribing",
                        progress=pct,
                        message=f"Transcribing speech... {m_done}:{s_done:02d} / {m_tot}:{s_tot:02d}",
                    )

            stt = transcribe_audio(wav_path, language=lang, progress_cb=_stt_progress)
            scene_cuts = detect_scene_cuts(local_video) if has_llm_key else []

        t_row = Transcript(
            project_id=project_id,
            language=stt["language"],
            full_text=stt["full_text"],
            segments=stt["segments"],
            scene_cuts=scene_cuts,
            audio_peaks=audio_peaks,
        )
        db.add(t_row)

        if proj.source_url:
            norm_url, url_hash = normalize_url_for_cache(proj.source_url)
            if not db.query(TranscriptCache).filter(TranscriptCache.url_hash == url_hash).first():
                db.add(
                    TranscriptCache(
                        url_hash=url_hash,
                        normalized_url=norm_url,
                        language=stt["language"],
                        duration=proj.duration,
                        full_text=stt["full_text"],
                        segments=stt["segments"],
                        scene_cuts=scene_cuts,
                        audio_peaks=audio_peaks,
                    )
                )
        db.commit()

        _upsert_job(db, project_id, "transcribe", "completed", 100, f"Transcribed {len(stt['segments'])} segments.", self.request.id)
        _update_project(db, project_id, stage="analyzing", progress=55, message="AI is identifying top viral moments...")
        next_stage_ready = True
        return "ok"
    except Exception as exc:
        logger.exception("transcribe_task failed for %s", project_id)
        _fail_project(db, project_id, "transcribe", str(exc))
        return "failed"
    finally:
        _cleanup_dir(work_dir)
        db.close()
        if next_stage_ready:
            dispatch_task(analyze_task, project_id)


@celery_app.task(bind=True, max_retries=2, default_retry_delay=10)
def analyze_task(self, project_id: str) -> str:
    db = SessionLocal()
    try:
        proj = db.get(Project, project_id)
        transcript = db.query(Transcript).filter(Transcript.project_id == project_id).first()
        if not proj or not transcript:
            raise RuntimeError("Project or transcript missing for AI analysis.")

        opts: dict[str, Any] = dict(proj.options or {})

        # All features (1080p, watermark-free) unlocked free of cost
        effective_resolution = opts.get("resolution", "1080p")
        effective_watermark = bool(opts.get("watermark", False))

        _upsert_job(db, project_id, "analyze", "running", 20, "Running LLM viral clip detection...", self.request.id)
        _update_project(db, project_id, stage="analyzing", progress=60, message="Scoring hooks, narrative arcs, and viral potential...")

        candidates = detect_viral_clips(
            segments=transcript.segments,
            scene_cuts=transcript.scene_cuts,
            audio_peaks=transcript.audio_peaks,
            video_title=proj.title,
            duration=proj.duration,
            num_clips=int(opts.get("num_clips", 5)),
            length_range=str(opts.get("length_range", "30-60s")),
            topic_focus=opts.get("topic_focus"),
        )

        # Clear any stale clips if re-running analysis
        db.query(Clip).filter(Clip.project_id == project_id).delete()
        db.commit()

        render_options = {
            "aspect_ratio": opts.get("aspect_ratio", "9:16"),
            "reframe_mode": opts.get("reframe_mode", "blur_letterbox"),
            "intro_hook_overlay": bool(opts.get("intro_hook_overlay", True)),
            "progress_bar": bool(opts.get("progress_bar", False)),
            "watermark": effective_watermark,
            "bg_music_preset": opts.get("bg_music_preset", "none"),
            "resolution": effective_resolution,
        }
        if proj.source_s3_key and "/audio." in proj.source_s3_key and proj.source_url:
            try:
                max_h = 720 if (effective_resolution == "720p" or (proj.duration and proj.duration > 300)) else 1080
                s_url, s_ua = _resolve_ytdlp_video_stream_url(proj.source_url, max_h=max_h)
                render_options["_video_stream_url"] = s_url
                if s_ua:
                    render_options["_video_user_agent"] = s_ua
            except Exception as exc:
                logger.warning("Pre-resolving stream URL failed: %s", exc)
        caption_style = opts.get("caption_style") or {}

        clip_ids: list[str] = []
        for idx, cand in enumerate(candidates):
            clip = Clip(
                project_id=project_id,
                start=cand.start,
                end=cand.end,
                title=cand.title,
                hook=cand.hook_text,
                score=cand.virality_score,
                score_breakdown=cand.score_breakdown.model_dump(),
                reasoning=cand.reasoning,
                hashtags=cand.suggested_hashtags,
                suggested_caption=cand.suggested_caption,
                caption_style=caption_style,
                render_options=render_options,
                status="queued",
                order_index=idx,
            )
            db.add(clip)
            db.flush()
            clip_ids.append(clip.id)

        db.commit()

        _upsert_job(db, project_id, "analyze", "completed", 100, f"Selected {len(clip_ids)} clips.", self.request.id)
        _update_project(db, project_id, stage="clipping", progress=70, message=f"Found {len(clip_ids)} viral clips. Rendering videos...")

        if not clip_ids:
            raise RuntimeError("No suitable clip segments could be extracted from this video.")

        _upsert_job(db, project_id, "render", "running", 0, f"Enqueued {len(clip_ids)} clip render tasks.")
        if settings.local_mode:
            def _run_local_renders(cids: list[str], pid: str) -> None:
                with ThreadPoolExecutor(max_workers=min(3, max(1, len(cids)))) as pool:
                    results = list(pool.map(lambda cid: render_clip_task(cid, False), cids))
                finalize_project_task(results, pid)

            _local_executor.submit(_run_local_renders, clip_ids, project_id)
        else:
            header = [render_clip_task.s(cid, False) for cid in clip_ids]
            chord(header)(finalize_project_task.s(project_id))
        return f"dispatched_{len(clip_ids)}"
    except Exception as exc:
        logger.exception("analyze_task failed for %s", project_id)
        _fail_project(db, project_id, "analyze", str(exc))
        return "failed"
    finally:
        db.close()


@celery_app.task(bind=True, max_retries=2, default_retry_delay=15)
def render_clip_task(self, clip_id: str, single_rerender: bool = True) -> str:
    db = SessionLocal()
    work_dir: Path | None = None
    try:
        clip = db.get(Clip, clip_id)
        if not clip:
            return "missing"
        proj = db.get(Project, clip.project_id)
        transcript = db.query(Transcript).filter(Transcript.project_id == clip.project_id).first()
        if not proj or not proj.source_s3_key or not transcript:
            raise RuntimeError("Missing project source or transcript for rendering.")

        if clip.status == "ready" and clip.output_s3_key and not single_rerender:
            return clip.output_s3_key

        clip.status = "rendering"
        clip.error_message = None
        db.commit()

        work_dir = Path(settings.temp_work_dir) / f"{proj.id}_{clip.id}"
        work_dir.mkdir(parents=True, exist_ok=True)
        local_out = work_dir / f"{clip.id}.mp4"
        r_opts = dict(clip.render_options or {})
        audio_source: Path | None = None
        video_ua: str | None = r_opts.get("_video_user_agent")

        if "/audio." in proj.source_s3_key:
            # Audio-first mode: seek directly to [clip.start, clip.end] on the remote video stream
            if settings.local_mode:
                audio_source = storage._local_path(proj.source_s3_key)
            else:
                audio_source = work_dir / Path(proj.source_s3_key).name
                storage.download_file(proj.source_s3_key, audio_source)

            stream_url = r_opts.get("_video_stream_url")
            if not stream_url and proj.source_url:
                stream_url, video_ua = _resolve_ytdlp_video_stream_url(proj.source_url, max_h=720)
            if not stream_url:
                raise RuntimeError("Missing source video stream URL for segment render.")
            local_src: str | Path = stream_url
        elif settings.local_mode:
            local_src = storage._local_path(proj.source_s3_key)
        else:
            local_src = work_dir / "source.mp4"
            storage.download_file(proj.source_s3_key, local_src)

        cmd, _ = build_clip_ffmpeg_command(
            source_video=local_src,
            output_mp4=local_out,
            work_dir=work_dir,
            start=clip.start,
            end=clip.end,
            segments=transcript.segments,
            hook_text=clip.hook,
            caption_style=clip.caption_style or {},
            caption_overrides=clip.caption_overrides,
            render_options=r_opts,
            audio_source=audio_source,
            video_user_agent=video_ua,
        )

        proc = subprocess.run(cmd, capture_output=True, text=True)
        if (proc.returncode != 0 or not local_out.exists()) and audio_source is not None and proj.source_url:
            # Fallback 1: refresh with web client URL + UA; Fallback 2: yt-dlp download_ranges local slice
            try:
                fresh_url, fresh_ua = _resolve_ytdlp_video_stream_url(proj.source_url, max_h=720, player_clients=["web"])
                cmd, _ = build_clip_ffmpeg_command(
                    source_video=fresh_url,
                    output_mp4=local_out,
                    work_dir=work_dir,
                    start=clip.start,
                    end=clip.end,
                    segments=transcript.segments,
                    hook_text=clip.hook,
                    caption_style=clip.caption_style or {},
                    caption_overrides=clip.caption_overrides,
                    render_options=r_opts,
                    audio_source=audio_source,
                    video_user_agent=fresh_ua,
                )
                proc = subprocess.run(cmd, capture_output=True, text=True)
            except Exception:
                pass
            if proc.returncode != 0 or not local_out.exists():
                seg_file = _download_ytdlp_video_segment(proj.source_url, clip.start, clip.end, work_dir, max_h=720)
                cmd, _ = build_clip_ffmpeg_command(
                    source_video=seg_file,
                    output_mp4=local_out,
                    work_dir=work_dir,
                    start=clip.start,
                    end=clip.end,
                    segments=transcript.segments,
                    hook_text=clip.hook,
                    caption_style=clip.caption_style or {},
                    caption_overrides=clip.caption_overrides,
                    render_options=r_opts,
                    audio_source=audio_source,
                    source_offset=clip.start,
                )
                proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0 or not local_out.exists():
            raise RuntimeError(f"FFmpeg render failed: {proc.stderr[-600:]}")

        s3_key = f"clips/{proj.id}/{clip.id}.mp4"
        storage.upload_file(local_out, s3_key, content_type="video/mp4")
        clip.output_s3_key = s3_key
        clip.output_url = f"/api/clips/{clip.id}/download"
        clip.status = "ready"
        db.commit()

        # Update render progress across sibling clips
        all_clips = db.query(Clip).filter(Clip.project_id == proj.id).all()
        ready_count = sum(1 for c in all_clips if c.status == "ready")
        total = max(1, len(all_clips))
        pct = 70 + int((ready_count / total) * 28)

        if not single_rerender:
            _upsert_job(db, proj.id, "render", "running", int((ready_count / total) * 100), f"Rendered {ready_count}/{total} clips.")
            _update_project(
                db,
                proj.id,
                stage="rendering",
                progress=pct,
                event_type="clip_ready",
                message=f"Rendered {ready_count}/{total} clips...",
            )
        else:
            publish_project_event(
                project_id=proj.id,
                event_type="clip_ready",
                stage="rendering",
                progress=100,
                message=f"Re-rendered clip: {clip.title}",
                extra={"clip_id": clip.id},
            )

        return s3_key
    except Exception as exc:
        logger.exception("render_clip_task failed for clip %s", clip_id)
        clip = db.get(Clip, clip_id)
        if clip:
            clip.status = "failed"
            clip.error_message = str(exc)[:500]
            db.commit()
        return "failed"
    finally:
        if work_dir:
            _cleanup_dir(work_dir)
        db.close()


@celery_app.task
def finalize_project_task(results: list[Any], project_id: str) -> str:
    db = SessionLocal()
    try:
        proj = db.get(Project, project_id)
        if not proj:
            return "missing"
        clips = db.query(Clip).filter(Clip.project_id == project_id).all()
        ready = [c for c in clips if c.status == "ready"]

        if not ready:
            _fail_project(db, project_id, "render", "All clip render jobs failed.")
            return "failed"

        _upsert_job(db, project_id, "render", "completed", 100, f"Finished rendering {len(ready)}/{len(clips)} clips.")
        _update_project(
            db,
            project_id,
            status="completed",
            stage="completed",
            progress=100,
            event_type="project_completed",
            message=f"All {len(ready)} viral clips are ready!",
        )

        # Increment user monthly usage & analytics
        user = db.get(User, proj.user_id)
        if user:
            user.monthly_videos_used += 1
            user.monthly_minutes_used = round(user.monthly_minutes_used + (proj.duration / 60.0), 2)
            if user.plan == "free" and user.credits > 0:
                user.credits -= 1
            db.add(
                AnalyticsEvent(
                    user_id=user.id,
                    event_name="project_completed",
                    metadata_json={"project_id": proj.id, "clips_ready": len(ready), "duration": proj.duration},
                )
            )
            db.commit()

            project_url = f"{settings.next_public_app_url}/projects/{proj.id}"
            send_completion_webhook(user.webhook_url, proj.id, "completed", proj.title, project_url, len(ready))
            send_completion_email(user.email, user.email_notifications, proj.title, project_url, len(ready), "completed")

        return "completed"
    finally:
        db.close()


@celery_app.task
def cleanup_expired_media_task() -> dict[str, int]:
    """Delete expired S3 source/clip assets older than MEDIA_RETENTION_DAYS and stale /tmp folders."""
    db = SessionLocal()
    deleted_objects = 0
    cleaned_dirs = 0
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.media_retention_days)
        old_projects = db.query(Project).filter(Project.created_at < cutoff).all()
        for proj in old_projects:
            if proj.source_s3_key:
                try:
                    storage.delete_object(proj.source_s3_key)
                    deleted_objects += 1
                except Exception:
                    pass
                proj.source_s3_key = None
            for clip in proj.clips:
                if clip.output_s3_key:
                    try:
                        storage.delete_object(clip.output_s3_key)
                        deleted_objects += 1
                    except Exception:
                        pass
                    clip.output_s3_key = None
                    clip.output_url = None
        db.commit()

        # Clean orphaned temp dirs older than 12 hours
        tmp_root = Path(settings.temp_work_dir)
        if tmp_root.exists():
            now_ts = time.time()
            for child in tmp_root.iterdir():
                if child.is_dir() and (now_ts - child.stat().st_mtime) > 12 * 3600:
                    shutil.rmtree(child, ignore_errors=True)
                    cleaned_dirs += 1
    finally:
        db.close()

    return {"deleted_objects": deleted_objects, "cleaned_dirs": cleaned_dirs}

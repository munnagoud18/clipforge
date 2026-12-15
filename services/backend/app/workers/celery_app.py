import sentry_sdk
from celery import Celery
from celery.schedules import crontab
from kombu import Queue

from app.core.config import get_settings

settings = get_settings()

if settings.sentry_dsn:
    sentry_sdk.init(dsn=settings.sentry_dsn, traces_sample_rate=0.1)

celery_app = Celery(
    "clipforge",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.pipeline"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="default",
    task_queues=(
        Queue("default"),
        Queue("download"),
        Queue("transcribe"),
        Queue("analyze"),
        Queue("render"),
    ),
    task_routes={
        "app.workers.pipeline.download_task": {"queue": "download"},
        "app.workers.pipeline.transcribe_task": {"queue": "transcribe"},
        "app.workers.pipeline.analyze_task": {"queue": "analyze"},
        "app.workers.pipeline.render_clip_task": {"queue": "render"},
        "app.workers.pipeline.finalize_project_task": {"queue": "default"},
        "app.workers.pipeline.cleanup_expired_media_task": {"queue": "default"},
    },
    beat_schedule={
        "cleanup-expired-media-every-6h": {
            "task": "app.workers.pipeline.cleanup_expired_media_task",
            "schedule": crontab(minute=0, hour="*/6"),
        }
    },
)

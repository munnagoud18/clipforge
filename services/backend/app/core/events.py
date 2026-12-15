import asyncio
import json
import logging
import threading
from collections import defaultdict
from typing import Any, Optional

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

_redis_client: Optional[redis.Redis] = None
_local_lock = threading.Lock()
_local_subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = defaultdict(list)


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


def channel_name(project_id: str) -> str:
    return f"project:{project_id}:events"


def subscribe_local_events(project_id: str) -> tuple[asyncio.AbstractEventLoop, asyncio.Queue]:
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()
    with _local_lock:
        _local_subscribers[project_id].append((loop, queue))
    return loop, queue


def unsubscribe_local_events(project_id: str, sub: tuple[asyncio.AbstractEventLoop, asyncio.Queue]) -> None:
    with _local_lock:
        subs = _local_subscribers.get(project_id, [])
        if sub in subs:
            subs.remove(sub)


def publish_project_event(
    project_id: str,
    event_type: str,
    stage: str,
    progress: int,
    message: str,
    extra: Optional[dict[str, Any]] = None,
) -> None:
    payload: dict[str, Any] = {
        "type": event_type,
        "project_id": project_id,
        "stage": stage,
        "progress": max(0, min(100, int(progress))),
        "message": message,
    }
    if extra:
        payload.update(extra)

    serialized = json.dumps(payload)
    if settings.local_mode:
        with _local_lock:
            subs = list(_local_subscribers.get(project_id, []))
        for loop, q in subs:
            try:
                loop.call_soon_threadsafe(q.put_nowait, serialized)
            except Exception:
                pass
        return

    try:
        client = get_redis()
        client.publish(channel_name(project_id), serialized)
    except Exception as exc:
        logger.warning("Failed to publish SSE event for project %s: %s", project_id, exc)

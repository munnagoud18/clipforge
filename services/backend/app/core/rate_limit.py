import time
from collections import defaultdict
from fastapi import HTTPException, Request, status

from app.core.config import get_settings
from app.core.events import get_redis

_local_buckets: dict[str, list[float]] = defaultdict(list)


def rate_limit(key_prefix: str, max_requests: int = 30, window_seconds: int = 60):
    """Redis sliding-window rate limiter FastAPI dependency (in-memory fallback in local_mode)."""

    async def _limiter(request: Request) -> None:
        settings = get_settings()
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - window_seconds
        redis_key = f"rl:{key_prefix}:{client_ip}"

        if settings.local_mode:
            hits = [t for t in _local_buckets[redis_key] if t > window_start]
            if len(hits) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait a moment and try again.",
                )
            hits.append(now)
            _local_buckets[redis_key] = hits
            return

        try:
            r = get_redis()
            pipe = r.pipeline()
            pipe.zremrangebyscore(redis_key, 0, window_start)
            pipe.zcard(redis_key)
            pipe.zadd(redis_key, {f"{now}": now})
            pipe.expire(redis_key, window_seconds + 5)
            _, count, _, _ = pipe.execute()
            if int(count) >= max_requests:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait a moment and try again.",
                )
        except HTTPException:
            raise
        except Exception:
            return

    return _limiter

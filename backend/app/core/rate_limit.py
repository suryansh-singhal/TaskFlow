"""Fixed-window rate limiter.

Uses Redis when reachable (shared across workers); otherwise falls back to a
per-process in-memory counter so local dev and tests work without Redis.
"""

import threading
import time

from fastapi import Request

from app.core.config import get_settings
from app.core.exceptions import RateLimitError
from app.core.redis import get_redis

_lock = threading.Lock()
_memory: dict[str, tuple[int, float]] = {}


def _parse(spec: str) -> tuple[int, int]:
    count, window = spec.split("/")
    return int(count), int(window)


def _hit_memory(key: str, window: int) -> int:
    now = time.monotonic()
    with _lock:
        count, expires = _memory.get(key, (0, 0.0))
        if now >= expires:
            count, expires = 0, now + window
        count += 1
        _memory[key] = (count, expires)
        return count


def _hit(key: str, window: int) -> int:
    r = get_redis()
    if r is not None:
        try:
            pipe = r.pipeline()
            pipe.incr(key)
            pipe.expire(key, window, nx=True)
            return int(pipe.execute()[0])
        except Exception:  # Redis down: degrade gracefully
            pass
    return _hit_memory(key, window)


def reset_memory_limits() -> None:
    with _lock:
        _memory.clear()


def rate_limit(name: str, setting_attr: str):
    """FastAPI dependency factory: `Depends(rate_limit("login", "rate_limit_login"))`."""

    async def dependency(request: Request) -> None:
        s = get_settings()
        if not s.rate_limit_enabled:
            return
        limit, window = _parse(getattr(s, setting_attr))
        client = request.client.host if request.client else "unknown"
        count = _hit(f"rl:{name}:{client}", window)
        if count > limit:
            raise RateLimitError("Too many requests, please try again later")

    return dependency

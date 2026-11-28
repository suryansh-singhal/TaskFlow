from functools import lru_cache

import redis

from app.core.config import get_settings


@lru_cache
def _client() -> redis.Redis | None:
    s = get_settings()
    if s.environment == "test":
        return None
    try:
        client = redis.Redis.from_url(s.redis_url, decode_responses=True, socket_timeout=1)
        client.ping()
        return client
    except Exception:
        return None


def get_redis() -> redis.Redis | None:
    """Returns a Redis client, or None if Redis is unavailable (callers must degrade)."""
    return _client()

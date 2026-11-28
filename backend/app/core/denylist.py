"""Access-token revocation list (by `jti`) so logout takes effect immediately
rather than waiting for the 15-minute expiry. Redis-backed with TTL; in-memory
fallback when Redis is unavailable."""

import threading
import time

from app.core.redis import get_redis

_lock = threading.Lock()
_mem: dict[str, float] = {}


def revoke_jti(jti: str, ttl_seconds: int) -> None:
    ttl = max(int(ttl_seconds), 1)
    r = get_redis()
    if r is not None:
        try:
            r.setex(f"denylist:{jti}", ttl, "1")
            return
        except Exception:
            pass
    with _lock:
        now = time.monotonic()
        for k in [k for k, exp in _mem.items() if exp < now]:
            _mem.pop(k, None)
        _mem[jti] = now + ttl


def is_revoked(jti: str) -> bool:
    r = get_redis()
    if r is not None:
        try:
            return bool(r.exists(f"denylist:{jti}"))
        except Exception:
            pass
    with _lock:
        exp = _mem.get(jti)
        return exp is not None and exp >= time.monotonic()

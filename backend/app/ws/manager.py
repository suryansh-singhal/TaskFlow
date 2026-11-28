"""Real-time fan-out.

Flow:  service mutation --(after DB commit)--> publish() --> Redis pub/sub
       --> every API process' listener --> local WebSocket rooms.

Without Redis (tests, single-process dev) publish() hands the event straight
to the local manager on the server's event loop, so behaviour is identical.
"""

import asyncio
import json
from collections import defaultdict
from datetime import UTC, datetime

from fastapi import WebSocket

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.redis import get_redis

log = get_logger(__name__)
CHANNEL = "taskflow:events"

_loop: asyncio.AbstractEventLoop | None = None


def set_event_loop(loop: asyncio.AbstractEventLoop | None) -> None:
    global _loop
    _loop = loop


class ConnectionManager:
    def __init__(self) -> None:
        self.rooms: dict[str, set[WebSocket]] = defaultdict(set)

    def join(self, room: str, ws: WebSocket) -> None:
        self.rooms[room].add(ws)

    def leave(self, room: str, ws: WebSocket) -> None:
        self.rooms[room].discard(ws)
        if not self.rooms[room]:
            self.rooms.pop(room, None)

    def leave_all(self, ws: WebSocket) -> None:
        for room in list(self.rooms):
            self.leave(room, ws)

    async def broadcast_local(self, room: str, event: dict) -> None:
        dead: list[WebSocket] = []
        for ws in list(self.rooms.get(room, ())):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.leave_all(ws)


manager = ConnectionManager()


def publish(room: str, event_type: str, data: dict | None = None) -> None:
    """Thread-safe: callable from sync endpoints and Celery workers."""
    event = {"type": event_type, "data": data or {}, "ts": datetime.now(UTC).isoformat()}
    r = get_redis()
    if r is not None:
        try:
            r.publish(CHANNEL, json.dumps({"room": room, "event": event}))
            return
        except Exception:
            log.warning("redis_publish_failed")
    if _loop is not None and _loop.is_running():
        asyncio.run_coroutine_threadsafe(manager.broadcast_local(room, event), _loop)


async def redis_listener() -> None:
    """Runs for the lifetime of each API process when Redis is available."""
    import redis.asyncio as aioredis

    s = get_settings()
    while True:
        try:
            client = aioredis.from_url(s.redis_url, decode_responses=True)
            pubsub = client.pubsub()
            await pubsub.subscribe(CHANNEL)
            async for message in pubsub.listen():
                if message.get("type") != "message":
                    continue
                payload = json.loads(message["data"])
                await manager.broadcast_local(payload["room"], payload["event"])
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.warning("redis_listener_error", error=repr(exc))
            await asyncio.sleep(2)


# --- presence ---------------------------------------------------------------
# user_id -> connection count per room. Stored in Redis when available so the
# view is shared across processes; otherwise in memory.
_presence_mem: dict[str, dict[str, int]] = defaultdict(dict)


def presence_join(room: str, user_id: str) -> None:
    r = get_redis()
    if r is not None:
        try:
            r.hincrby(f"presence:{room}", user_id, 1)
            r.expire(f"presence:{room}", 3600)
            return
        except Exception:
            pass
    _presence_mem[room][user_id] = _presence_mem[room].get(user_id, 0) + 1


def presence_leave(room: str, user_id: str) -> None:
    r = get_redis()
    if r is not None:
        try:
            if r.hincrby(f"presence:{room}", user_id, -1) <= 0:
                r.hdel(f"presence:{room}", user_id)
            return
        except Exception:
            pass
    count = _presence_mem[room].get(user_id, 0) - 1
    if count <= 0:
        _presence_mem[room].pop(user_id, None)
    else:
        _presence_mem[room][user_id] = count


def presence_list(room: str) -> list[str]:
    r = get_redis()
    if r is not None:
        try:
            return [k for k, v in r.hgetall(f"presence:{room}").items() if int(v) > 0]
        except Exception:
            pass
    return [k for k, v in _presence_mem[room].items() if v > 0]

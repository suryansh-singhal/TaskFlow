"""WebSocket endpoint.

Protocol (JSON text frames):
  client -> {"type": "auth", "token": "<access token>"}      (must be first, within 5 s)
  server -> {"type": "auth.ok"}
  client -> {"type": "subscribe",   "project_id": "<uuid>"}
  server -> {"type": "subscribed",  "room": "project:<uuid>", "presence": [user ids]}
  client -> {"type": "unsubscribe", "project_id": "<uuid>"}
  client -> {"type": "ping"}  /  server -> {"type": "pong"}
  server -> {"type": "task.updated" | "task.moved" | ..., "data": {...}, "ts": "..."}

The token is sent in the first frame, not the URL, so it never lands in proxy
or access logs. Subscriptions are authorised per project against workspace
membership, exactly like the REST API.
"""

import asyncio
import uuid

import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.core import security
from app.core.denylist import is_revoked
from app.db.session import get_sessionmaker
from app.models import Project, User
from app.repositories.workspace_repo import WorkspaceRepository
from app.ws.manager import manager, presence_join, presence_leave, presence_list, publish

router = APIRouter()

AUTH_TIMEOUT_SECONDS = 5


def _authenticate(token: str) -> uuid.UUID | None:
    try:
        payload = security.decode_token(token, "access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError):
        return None
    if is_revoked(payload["jti"]):
        return None
    db = get_sessionmaker()()
    try:
        user = db.get(User, user_id)
        return user_id if user and user.is_active else None
    finally:
        db.close()


def _can_view_project(user_id: uuid.UUID, project_id: uuid.UUID) -> bool:
    db = get_sessionmaker()()
    try:
        project = db.get(Project, project_id)
        return bool(project and WorkspaceRepository(db).get_membership(project.workspace_id, user_id))
    finally:
        db.close()


@router.websocket("/ws")
async def websocket_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    user_id: uuid.UUID | None = None
    rooms: set[str] = set()
    try:
        try:
            first = await asyncio.wait_for(ws.receive_json(), timeout=AUTH_TIMEOUT_SECONDS)
        except (asyncio.TimeoutError, ValueError):
            await ws.close(code=4401)
            return
        if first.get("type") != "auth" or not isinstance(first.get("token"), str):
            await ws.close(code=4401)
            return
        user_id = await run_in_threadpool(_authenticate, first["token"])
        if user_id is None:
            await ws.close(code=4401)
            return

        user_room = f"user:{user_id}"
        manager.join(user_room, ws)
        rooms.add(user_room)
        await ws.send_json({"type": "auth.ok"})

        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            if kind == "ping":
                await ws.send_json({"type": "pong"})
                continue
            if kind not in ("subscribe", "unsubscribe"):
                await ws.send_json({"type": "error", "message": "Unknown message type"})
                continue
            try:
                project_id = uuid.UUID(str(msg.get("project_id")))
            except ValueError:
                await ws.send_json({"type": "error", "message": "Invalid project_id"})
                continue
            room = f"project:{project_id}"

            if kind == "subscribe":
                if room in rooms:
                    continue
                if not await run_in_threadpool(_can_view_project, user_id, project_id):
                    await ws.send_json({"type": "error", "message": "Project not found"})
                    continue
                manager.join(room, ws)
                rooms.add(room)
                presence_join(room, str(user_id))
                await ws.send_json({"type": "subscribed", "room": room, "presence": presence_list(room)})
                publish(room, "presence.update", {"users": presence_list(room)})
            elif room in rooms:
                manager.leave(room, ws)
                rooms.discard(room)
                presence_leave(room, str(user_id))
                publish(room, "presence.update", {"users": presence_list(room)})
    except (WebSocketDisconnect, RuntimeError):
        pass
    except ValueError:  # malformed JSON frame
        await ws.close(code=1003)
    finally:
        manager.leave_all(ws)
        if user_id is not None:
            for room in rooms:
                if room.startswith("project:"):
                    presence_leave(room, str(user_id))
                    publish(room, "presence.update", {"users": presence_list(room)})

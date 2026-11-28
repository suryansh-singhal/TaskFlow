"""Cross-cutting helpers: activity log, notifications, realtime events."""

import re
import uuid

from sqlalchemy.orm import Session

from app.db.hooks import after_commit
from app.models import NotificationType, User
from app.repositories.misc_repo import ActivityRepository, NotificationRepository
from app.ws.manager import publish

MENTION_RE = re.compile(r"(?<![\w@])@([A-Za-z0-9._-]{2,64})")


def record_activity(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    action: str,
    summary: str,
    project_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    meta: dict | None = None,
) -> None:
    ActivityRepository(db).add(
        workspace_id=workspace_id,
        project_id=project_id,
        task_id=task_id,
        actor_id=actor_id,
        action=action,
        summary=summary[:400],
        meta=meta,
    )


def notify(
    db: Session,
    *,
    recipient_id: uuid.UUID,
    actor_id: uuid.UUID | None,
    type: NotificationType,
    title: str,
    body: str | None = None,
    workspace_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
) -> None:
    if actor_id is not None and recipient_id == actor_id:
        return  # never notify people about their own actions
    n = NotificationRepository(db).add(
        user_id=recipient_id,
        workspace_id=workspace_id,
        type=type,
        title=title[:200],
        body=body,
        task_id=task_id,
        project_id=project_id,
    )
    nid = str(n.id)
    after_commit(db, lambda: publish(f"user:{recipient_id}", "notification.new", {"id": nid}))


def emit(db: Session, room: str, event_type: str, data: dict) -> None:
    """Queue a realtime event; delivered only if the transaction commits."""
    after_commit(db, lambda: publish(room, event_type, data))


def emit_project(
    db: Session, project_id: uuid.UUID, event_type: str, actor_id: uuid.UUID, **data: object
) -> None:
    payload = {"project_id": str(project_id), "actor_id": str(actor_id)}
    payload.update({k: str(v) if isinstance(v, uuid.UUID) else v for k, v in data.items()})
    emit(db, f"project:{project_id}", event_type, payload)


def mentioned_users(body: str, candidates: list[User]) -> list[User]:
    """@handle where handle is the part of the email before '@'."""
    handles = {m.lower() for m in MENTION_RE.findall(body)}
    if not handles:
        return []
    return [u for u in candidates if u.email.split("@")[0].lower() in handles]

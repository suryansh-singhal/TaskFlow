from datetime import date, timedelta

from sqlalchemy import delete, select

from app.core.logging import get_logger
from app.db.base import utcnow
from app.db.session import get_sessionmaker
from app.models import (
    Notification,
    NotificationType,
    PasswordResetToken,
    RefreshToken,
    Task,
    TaskStatus,
)
from app.services import email as email_service
from app.tasks.celery_app import celery_app
from app.ws.manager import publish

log = get_logger(__name__)


@celery_app.task(name="taskflow.send_email", bind=True, max_retries=3, default_retry_delay=30)
def send_email(self, to: str, subject: str, body: str) -> None:
    try:
        email_service.deliver(to, subject, body)
    except Exception as exc:  # retry transient failures
        raise self.retry(exc=exc)


@celery_app.task(name="taskflow.send_deadline_reminders")
def send_deadline_reminders() -> int:
    """Notify assignees of tasks due within 24h (or already overdue) once per task."""
    db = get_sessionmaker()()
    created = 0
    try:
        horizon = date.today() + timedelta(days=1)
        tasks = db.scalars(
            select(Task).where(
                Task.assignee_id.is_not(None),
                Task.due_date.is_not(None),
                Task.due_date <= horizon,
                Task.status != TaskStatus.DONE,
            )
        ).unique()
        for t in tasks:
            already = db.scalar(
                select(Notification.id).where(
                    Notification.user_id == t.assignee_id,
                    Notification.task_id == t.id,
                    Notification.type == NotificationType.DEADLINE,
                )
            )
            if already:
                continue
            overdue = t.due_date < date.today()
            n = Notification(
                user_id=t.assignee_id,
                workspace_id=t.workspace_id,
                type=NotificationType.DEADLINE,
                title=("Overdue: " if overdue else "Due soon: ") + t.title,
                body=f"Due {t.due_date.isoformat()}",
                task_id=t.id,
                project_id=t.project_id,
                created_at=utcnow(),
            )
            db.add(n)
            db.flush()
            created += 1
            publish(f"user:{t.assignee_id}", "notification.new", {"id": str(n.id)})
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    log.info("deadline_reminders_done", created=created)
    return created


@celery_app.task(name="taskflow.purge_expired_tokens")
def purge_expired_tokens() -> int:
    db = get_sessionmaker()()
    try:
        cutoff = utcnow() - timedelta(days=1)
        a = db.execute(delete(RefreshToken).where(RefreshToken.expires_at < cutoff))
        b = db.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at < cutoff))
        db.commit()
        return (a.rowcount or 0) + (b.rowcount or 0)
    finally:
        db.close()

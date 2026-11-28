"""Enqueue background work after the DB commit; run inline when no broker is
available (tests, quick local runs) so features still work end to end."""

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.hooks import after_commit

log = get_logger(__name__)


def enqueue_email(db: Session, to: str, subject: str, body: str) -> None:
    def _go() -> None:
        s = get_settings()
        if s.environment == "test" or s.celery_task_always_eager:
            from app.services import email

            email.deliver(to, subject, body)
            return
        try:
            from app.tasks.jobs import send_email

            send_email.delay(to, subject, body)
        except Exception:
            log.warning("celery_unavailable_sending_inline")
            from app.services import email

            email.deliver(to, subject, body)

    after_commit(db, _go)

"""Run side effects (WebSocket pushes, Celery dispatch) only after the database
transaction actually commits, and drop them if it rolls back."""

from collections.abc import Callable

from sqlalchemy import event
from sqlalchemy.orm import Session

_KEY = "after_commit_callbacks"


def after_commit(db: Session, fn: Callable[[], None]) -> None:
    db.info.setdefault(_KEY, []).append(fn)


@event.listens_for(Session, "after_commit")
def _run_callbacks(session: Session) -> None:
    callbacks = session.info.pop(_KEY, [])
    for fn in callbacks:
        try:
            fn()
        except Exception:  # side effects must never break a committed request
            from app.core.logging import get_logger

            get_logger(__name__).exception("after_commit_callback_failed")


@event.listens_for(Session, "after_rollback")
def _drop_callbacks(session: Session) -> None:
    session.info.pop(_KEY, None)

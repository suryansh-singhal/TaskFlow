import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models import User
from app.repositories.misc_repo import NotificationRepository
from app.schemas.common import Message, Page
from app.schemas.task import NotificationOut
from app.services.insights_service import InsightsService

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("", response_model=Page[NotificationOut])
def list_notifications(
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return InsightsService(db).notifications(user, unread_only, page, page_size)


@router.get("/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"count": NotificationRepository(db).unread_count(user.id)}


@router.post("/read-all", response_model=Message)
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    NotificationRepository(db).mark_all_read(user.id)
    return Message(message="All notifications marked as read")


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    n = NotificationRepository(db).get_for_user(notification_id, user.id)
    if n is None:
        raise NotFoundError("Notification not found")
    n.is_read = True
    return n

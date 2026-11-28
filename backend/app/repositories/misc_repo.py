import uuid

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models import ActivityLog, Attachment, Comment, Notification, NotificationType


class CommentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, comment_id: uuid.UUID, task_id: uuid.UUID) -> Comment | None:
        return self.db.scalar(select(Comment).where(Comment.id == comment_id, Comment.task_id == task_id))

    def add(self, **kw) -> Comment:
        c = Comment(**kw)
        self.db.add(c)
        self.db.flush()
        return c

    def delete(self, c: Comment) -> None:
        self.db.delete(c)
        self.db.flush()

    def list_for_task(self, task_id: uuid.UUID) -> list[Comment]:
        return list(
            self.db.scalars(
                select(Comment).where(Comment.task_id == task_id).order_by(Comment.created_at)
            ).unique()
        )


class AttachmentRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, attachment_id: uuid.UUID, task_id: uuid.UUID) -> Attachment | None:
        return self.db.scalar(
            select(Attachment).where(Attachment.id == attachment_id, Attachment.task_id == task_id)
        )

    def add(self, **kw) -> Attachment:
        a = Attachment(created_at=utcnow(), **kw)
        self.db.add(a)
        self.db.flush()
        return a

    def delete(self, a: Attachment) -> None:
        self.db.delete(a)
        self.db.flush()

    def list_for_task(self, task_id: uuid.UUID) -> list[Attachment]:
        return list(
            self.db.scalars(
                select(Attachment).where(Attachment.task_id == task_id).order_by(Attachment.created_at)
            )
        )


class NotificationRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, **kw) -> Notification:
        n = Notification(created_at=utcnow(), **kw)
        self.db.add(n)
        self.db.flush()
        return n

    def list_for_user(
        self, user_id: uuid.UUID, *, unread_only: bool, offset: int, limit: int
    ) -> tuple[list[Notification], int]:
        where = [Notification.user_id == user_id]
        if unread_only:
            where.append(Notification.is_read.is_(False))
        total = self.db.scalar(select(func.count()).select_from(Notification).where(*where)) or 0
        rows = list(
            self.db.scalars(
                select(Notification).where(*where).order_by(Notification.created_at.desc()).offset(offset).limit(limit)
            )
        )
        return rows, total

    def unread_count(self, user_id: uuid.UUID) -> int:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Notification)
                .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            )
            or 0
        )

    def get_for_user(self, notification_id: uuid.UUID, user_id: uuid.UUID) -> Notification | None:
        return self.db.scalar(
            select(Notification).where(Notification.id == notification_id, Notification.user_id == user_id)
        )

    def mark_all_read(self, user_id: uuid.UUID) -> None:
        self.db.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True)
        )

    def deadline_notified(self, user_id: uuid.UUID, task_id: uuid.UUID) -> bool:
        """Dedup for deadline reminders."""
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Notification)
                .where(
                    Notification.user_id == user_id,
                    Notification.task_id == task_id,
                    Notification.type == NotificationType.DEADLINE,
                )
            )
            or 0
        ) > 0


class ActivityRepository:
    def __init__(self, db: Session):
        self.db = db

    def add(self, **kw) -> ActivityLog:
        a = ActivityLog(created_at=utcnow(), **kw)
        self.db.add(a)
        self.db.flush()
        return a

    def list(
        self, *, workspace_id: uuid.UUID, project_id: uuid.UUID | None = None,
        task_id: uuid.UUID | None = None, offset: int = 0, limit: int = 30,
    ) -> tuple[list[ActivityLog], int]:
        where = [ActivityLog.workspace_id == workspace_id]
        if project_id:
            where.append(ActivityLog.project_id == project_id)
        if task_id:
            where.append(ActivityLog.task_id == task_id)
        total = self.db.scalar(select(func.count()).select_from(ActivityLog).where(*where)) or 0
        rows = list(
            self.db.scalars(
                select(ActivityLog).where(*where).order_by(ActivityLog.created_at.desc()).offset(offset).limit(limit)
            ).unique()
        )
        return rows, total

"""Comments (with mentions) and attachments."""

import os
import re
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.api.deps import TaskCtx
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationFailure
from app.models import Attachment, Comment, NotificationType
from app.repositories.misc_repo import AttachmentRepository, CommentRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.task import CommentCreate, CommentUpdate
from app.services.common import emit_project, mentioned_users, notify, record_activity

# Magic-number signatures: never trust the client-supplied Content-Type alone.
SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "application/pdf": (b"%PDF-",),
}
EXTENSIONS = {
    "image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif",
    "application/pdf": ".pdf", "text/plain": ".txt",
}


def sanitize_filename(name: str) -> str:
    name = os.path.basename(name.replace("\\", "/"))
    name = re.sub(r"[^\w.\- ]", "_", name).strip(" .")
    return name[:200] or "file"


class CollabService:
    def __init__(self, db: Session):
        self.db = db
        self.comments = CommentRepository(db)
        self.attachments = AttachmentRepository(db)
        self.settings = get_settings()

    # --------------------------------------------------------------- comments
    def add_comment(self, tctx: TaskCtx, data: CommentCreate) -> Comment:
        pctx = tctx.project
        pctx.require_can_work()
        task, user = tctx.task, pctx.ws.user
        if data.parent_id:
            parent = self.comments.get(data.parent_id, task.id)
            if parent is None:
                raise NotFoundError("Parent comment not found")
            if parent.parent_id is not None:
                raise ValidationFailure("Replies can only be one level deep")

        comment = self.comments.add(
            task_id=task.id, author_id=user.id, parent_id=data.parent_id, body=data.body.strip()
        )
        self.db.refresh(comment)

        key = f"{pctx.project.key}-{task.number}"
        members = [m.user for m in WorkspaceRepository(self.db).list_members(task.workspace_id)]
        mentioned = mentioned_users(comment.body, members)
        mentioned_ids = {u.id for u in mentioned}
        for u in mentioned:
            notify(
                self.db, recipient_id=u.id, actor_id=user.id, type=NotificationType.MENTION,
                title=f"{user.full_name} mentioned you on {key}", body=comment.body[:200],
                workspace_id=task.workspace_id, task_id=task.id, project_id=task.project_id,
            )
        for rid in {task.assignee_id, task.reporter_id} - {None} - mentioned_ids:
            notify(
                self.db, recipient_id=rid, actor_id=user.id, type=NotificationType.COMMENT,
                title=f"{user.full_name} commented on {key}", body=comment.body[:200],
                workspace_id=task.workspace_id, task_id=task.id, project_id=task.project_id,
            )
        record_activity(
            self.db, workspace_id=task.workspace_id, project_id=task.project_id, task_id=task.id,
            actor_id=user.id, action="comment.created", summary=f"{user.full_name} commented on {key}",
        )
        emit_project(self.db, task.project_id, "comment.created", user.id, task_id=task.id)
        return comment

    def list_comments(self, tctx: TaskCtx) -> list[Comment]:
        return self.comments.list_for_task(tctx.task.id)

    def update_comment(self, tctx: TaskCtx, comment_id: uuid.UUID, data: CommentUpdate) -> Comment:
        c = self._own_or_admin(tctx, comment_id, allow_admin=False)
        c.body = data.body.strip()
        self.db.flush()
        emit_project(self.db, tctx.task.project_id, "comment.updated", tctx.ws.user.id, task_id=tctx.task.id)
        return c

    def delete_comment(self, tctx: TaskCtx, comment_id: uuid.UUID) -> None:
        c = self._own_or_admin(tctx, comment_id, allow_admin=True)
        self.comments.delete(c)
        emit_project(self.db, tctx.task.project_id, "comment.deleted", tctx.ws.user.id, task_id=tctx.task.id)

    def _own_or_admin(self, tctx: TaskCtx, comment_id: uuid.UUID, allow_admin: bool) -> Comment:
        c = self.comments.get(comment_id, tctx.task.id)
        if c is None:
            raise NotFoundError("Comment not found")
        user = tctx.ws.user
        if c.author_id != user.id and not (allow_admin and tctx.ws.is_admin):
            raise ForbiddenError("You can only modify your own comments")
        return c

    # ----------------------------------------------------------- attachments
    def upload(self, tctx: TaskCtx, filename: str, content_type: str, data: bytes) -> Attachment:
        pctx = tctx.project
        pctx.require_can_work()
        s = self.settings
        if len(data) == 0:
            raise ValidationFailure("File is empty")
        if len(data) > s.max_upload_bytes:
            raise ValidationFailure(f"File exceeds the {s.max_upload_bytes // (1024 * 1024)} MB limit")
        ctype = (content_type or "").split(";")[0].strip().lower()
        if ctype not in s.allowed_upload_types:
            raise ValidationFailure("This file type is not allowed")
        if ctype in SIGNATURES and not any(data.startswith(sig) for sig in SIGNATURES[ctype]):
            raise ValidationFailure("File contents do not match the declared type")
        if ctype == "text/plain":
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                raise ValidationFailure("Text files must be UTF-8")

        # Stored under a random name: user input never reaches the filesystem path.
        stored = uuid.uuid4().hex + EXTENSIONS.get(ctype, "")
        directory = Path(s.upload_dir)
        directory.mkdir(parents=True, exist_ok=True)
        (directory / stored).write_bytes(data)

        att = self.attachments.add(
            task_id=tctx.task.id, uploaded_by=pctx.ws.user.id, filename=sanitize_filename(filename),
            stored_name=stored, content_type=ctype, size_bytes=len(data),
        )
        emit_project(self.db, tctx.task.project_id, "task.updated", pctx.ws.user.id, task_id=tctx.task.id)
        return att

    def get_attachment(self, tctx: TaskCtx, attachment_id: uuid.UUID) -> tuple[Attachment, Path]:
        a = self.attachments.get(attachment_id, tctx.task.id)
        if a is None:
            raise NotFoundError("Attachment not found")
        path = Path(self.settings.upload_dir) / a.stored_name
        if not path.is_file():
            raise NotFoundError("Attachment file is missing")
        return a, path

    def delete_attachment(self, tctx: TaskCtx, attachment_id: uuid.UUID) -> None:
        tctx.project.require_can_work()
        a = self.attachments.get(attachment_id, tctx.task.id)
        if a is None:
            raise NotFoundError("Attachment not found")
        if a.uploaded_by != tctx.ws.user.id and not tctx.ws.is_admin:
            raise ForbiddenError("Only the uploader or an admin can delete this attachment")
        path = Path(self.settings.upload_dir) / a.stored_name
        self.attachments.delete(a)
        path.unlink(missing_ok=True)

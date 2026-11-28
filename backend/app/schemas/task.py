import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.models.enums import NotificationType, Priority, TaskStatus
from app.schemas.auth import UserBrief
from app.schemas.common import ORMModel
from app.schemas.workspace import LabelOut


class SubtaskOut(ORMModel):
    id: uuid.UUID
    title: str
    is_done: bool
    position: float


class SubtaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)


class SubtaskUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=300)
    is_done: bool | None = None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(None, max_length=20000)
    status: TaskStatus = TaskStatus.TODO
    priority: Priority = Priority.MEDIUM
    due_date: date | None = None
    assignee_id: uuid.UUID | None = None
    label_ids: list[uuid.UUID] = []


class TaskUpdate(BaseModel):
    """Partial update. Only fields present in the request body are applied,
    so `assignee_id: null` unassigns while omitting it leaves it alone."""

    title: str | None = Field(None, min_length=1, max_length=300)
    description: str | None = Field(None, max_length=20000)
    priority: Priority | None = None
    due_date: date | None = None
    assignee_id: uuid.UUID | None = None
    label_ids: list[uuid.UUID] | None = None


class TaskMove(BaseModel):
    status: TaskStatus
    # Drop the task between these two neighbours (either may be None at the edges).
    before_id: uuid.UUID | None = None
    after_id: uuid.UUID | None = None


class TaskBrief(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    number: int
    title: str
    status: TaskStatus
    priority: Priority


class TaskOut(ORMModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    project_id: uuid.UUID
    number: int
    title: str
    description: str | None
    status: TaskStatus
    priority: Priority
    due_date: date | None
    position: float
    assignee: UserBrief | None
    reporter: UserBrief
    labels: list[LabelOut] = []
    subtasks_total: int = 0
    subtasks_done: int = 0
    comment_count: int = 0
    is_blocked: bool = False
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskDetail(TaskOut):
    subtasks: list[SubtaskOut] = []
    blocked_by: list[TaskBrief] = []
    blocking: list[TaskBrief] = []


class DependencyAdd(BaseModel):
    depends_on_id: uuid.UUID


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    parent_id: uuid.UUID | None = None


class CommentUpdate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class CommentOut(ORMModel):
    id: uuid.UUID
    task_id: uuid.UUID
    parent_id: uuid.UUID | None
    body: str
    author: UserBrief
    created_at: datetime
    updated_at: datetime


class AttachmentOut(ORMModel):
    id: uuid.UUID
    task_id: uuid.UUID
    filename: str
    content_type: str
    size_bytes: int
    uploaded_by: uuid.UUID
    created_at: datetime


class NotificationOut(ORMModel):
    id: uuid.UUID
    type: NotificationType
    title: str
    body: str | None
    task_id: uuid.UUID | None
    project_id: uuid.UUID | None
    workspace_id: uuid.UUID | None
    is_read: bool
    created_at: datetime


class SearchResults(BaseModel):
    tasks: list[TaskBrief]
    projects: list[dict]
    members: list[UserBrief]

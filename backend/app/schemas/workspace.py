import uuid
from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.enums import Priority, ProjectStatus, WorkspaceRole
from app.schemas.auth import UserBrief
from app.schemas.common import ORMModel


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(None, max_length=2000)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, max_length=2000)


class WorkspaceOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    owner_id: uuid.UUID
    created_at: datetime
    my_role: WorkspaceRole | None = None


class MemberOut(ORMModel):
    id: uuid.UUID
    user: UserBrief
    role: WorkspaceRole
    joined_at: datetime


class MemberRoleUpdate(BaseModel):
    role: WorkspaceRole


class InviteCreate(BaseModel):
    email: EmailStr
    role: WorkspaceRole = WorkspaceRole.MEMBER


class InvitationOut(ORMModel):
    id: uuid.UUID
    email: str
    role: WorkspaceRole
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class InvitationCreated(InvitationOut):
    # The raw token is only ever returned once, at creation time.
    invite_link: str


class AcceptInvite(BaseModel):
    token: str


class ProjectCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    key: str | None = Field(None, pattern=r"^[A-Za-z][A-Za-z0-9]{1,7}$")
    description: str | None = Field(None, max_length=5000)
    status: ProjectStatus = ProjectStatus.ACTIVE
    priority: Priority = Priority.MEDIUM
    deadline: date | None = None
    member_ids: list[uuid.UUID] = []


class ProjectUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, max_length=5000)
    status: ProjectStatus | None = None
    priority: Priority | None = None
    deadline: date | None = None


class ProjectMemberOut(ORMModel):
    id: uuid.UUID
    user: UserBrief


class ProjectOut(ORMModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    name: str
    key: str
    description: str | None
    status: ProjectStatus
    priority: Priority
    deadline: date | None
    created_at: datetime
    members: list[ProjectMemberOut] = []
    total_tasks: int = 0
    done_tasks: int = 0


class ProjectMemberAdd(BaseModel):
    user_id: uuid.UUID


class ActivityOut(ORMModel):
    id: uuid.UUID
    action: str
    summary: str
    task_id: uuid.UUID | None
    project_id: uuid.UUID | None
    actor: UserBrief | None
    created_at: datetime


class LabelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    color: str = Field("#64748b", pattern=r"^#[0-9a-fA-F]{6}$")


class LabelOut(ORMModel):
    id: uuid.UUID
    name: str
    color: str

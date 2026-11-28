import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceCtx, get_current_user, workspace_ctx
from app.core.exceptions import ValidationFailure
from app.db.session import get_db
from app.models import Priority, TaskStatus, User, WorkspaceRole
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.analytics import DashboardOut
from app.schemas.common import Message, Page
from app.schemas.task import SearchResults, TaskOut
from app.schemas.workspace import (
    AcceptInvite,
    ActivityOut,
    InvitationCreated,
    InvitationOut,
    InviteCreate,
    LabelCreate,
    LabelOut,
    MemberOut,
    MemberRoleUpdate,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services.insights_service import InsightsService
from app.services.project_service import ProjectService
from app.services.task_service import TaskService
from app.services.workspace_service import WorkspaceService

router = APIRouter(tags=["workspaces"])


def _out(ws, role) -> WorkspaceOut:
    out = WorkspaceOut.model_validate(ws)
    out.my_role = role
    return out


@router.get("/workspaces", response_model=list[WorkspaceOut])
def list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return [_out(w, r) for w, r in WorkspaceRepository(db).list_for_user(user.id)]


@router.post("/workspaces", response_model=WorkspaceOut, status_code=201)
def create_workspace(data: WorkspaceCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = WorkspaceService(db).create(user, data)
    return _out(ws, WorkspaceRole.OWNER)


@router.get("/workspaces/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return _out(ctx.workspace, ctx.role)


@router.patch("/workspaces/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(data: WorkspaceUpdate, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    ws = WorkspaceService(ctx.db).update(ctx, data)
    return _out(ws, ctx.role)


@router.delete("/workspaces/{workspace_id}", status_code=204)
def delete_workspace(ctx: WorkspaceCtx = Depends(workspace_ctx)):
    WorkspaceService(ctx.db).delete(ctx)


# --- members --------------------------------------------------------------------
@router.get("/workspaces/{workspace_id}/members", response_model=list[MemberOut])
def list_members(ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return WorkspaceRepository(ctx.db).list_members(ctx.workspace.id)


@router.patch("/workspaces/{workspace_id}/members/{member_id}", response_model=MemberOut)
def change_member_role(member_id: uuid.UUID, data: MemberRoleUpdate, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return WorkspaceService(ctx.db).change_role(ctx, member_id, data.role)


@router.delete("/workspaces/{workspace_id}/members/{member_id}", status_code=204)
def remove_member(member_id: uuid.UUID, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    WorkspaceService(ctx.db).remove_member(ctx, member_id)


# --- invitations ----------------------------------------------------------------
@router.get("/workspaces/{workspace_id}/invitations", response_model=list[InvitationOut])
def list_invitations(ctx: WorkspaceCtx = Depends(workspace_ctx)):
    ctx.require_admin()
    return WorkspaceRepository(ctx.db).list_invitations(ctx.workspace.id)


@router.post("/workspaces/{workspace_id}/invitations", response_model=InvitationCreated, status_code=201)
def invite(data: InviteCreate, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    inv, link = WorkspaceService(ctx.db).invite(ctx, data)
    return InvitationCreated(**InvitationOut.model_validate(inv).model_dump(), invite_link=link)


@router.delete("/workspaces/{workspace_id}/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: uuid.UUID, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    WorkspaceService(ctx.db).revoke_invitation(ctx, invitation_id)


@router.post("/invitations/accept", response_model=WorkspaceOut)
def accept_invitation(data: AcceptInvite, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ws = WorkspaceService(db).accept_invitation(user, data.token)
    membership = WorkspaceRepository(db).get_membership(ws.id, user.id)
    return _out(ws, membership.role)


# --- labels ---------------------------------------------------------------------
@router.get("/workspaces/{workspace_id}/labels", response_model=list[LabelOut])
def list_labels(ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return WorkspaceRepository(ctx.db).list_labels(ctx.workspace.id)


@router.post("/workspaces/{workspace_id}/labels", response_model=LabelOut, status_code=201)
def create_label(data: LabelCreate, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return WorkspaceService(ctx.db).create_label(ctx, data)


# --- workspace-wide views ----------------------------------------------------------
@router.get("/workspaces/{workspace_id}/dashboard", response_model=DashboardOut)
def dashboard(project_id: uuid.UUID | None = None, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return InsightsService(ctx.db).dashboard(ctx, project_id)


@router.get("/workspaces/{workspace_id}/search", response_model=SearchResults)
def search(q: str = Query(min_length=2, max_length=100), ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return InsightsService(ctx.db).search(ctx, q)


@router.get("/workspaces/{workspace_id}/activity", response_model=Page[ActivityOut])
def workspace_activity(
    page: int = Query(1, ge=1), page_size: int = Query(30, ge=1, le=100),
    ctx: WorkspaceCtx = Depends(workspace_ctx),
):
    return ProjectService(ctx.db).activity(ctx, None, page, page_size)


@router.get("/workspaces/{workspace_id}/tasks", response_model=Page[TaskOut])
def workspace_tasks(
    assignee: str | None = Query(None, description="User id or 'me'"),
    unassigned: bool = False,
    status: list[TaskStatus] = Query(default=[]),
    priority: list[Priority] = Query(default=[]),
    label_id: uuid.UUID | None = None,
    due_before: date | None = None,
    due_after: date | None = None,
    overdue: bool = False,
    q: str | None = Query(None, max_length=100),
    sort: str = Query("due_date", pattern="^(created_at|updated_at|due_date|title|priority|position)$"),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: WorkspaceCtx = Depends(workspace_ctx),
):
    """Cross-project task list. `assignee=me` powers the personal dashboard."""
    assignee_id = None
    if assignee == "me":
        assignee_id = ctx.user.id
    elif assignee:
        try:
            assignee_id = uuid.UUID(assignee)
        except ValueError:
            raise ValidationFailure("assignee must be a user id or 'me'")
    svc = TaskService(ctx.db)
    filters = svc.filters_for_workspace(
        ctx, assignee_id=assignee_id, unassigned=unassigned, statuses=status, priorities=priority,
        label_id=label_id, due_before=due_before, due_after=due_after, overdue=overdue, q=q,
        sort=sort, order=order,
    )
    return svc.list(filters, page, page_size)

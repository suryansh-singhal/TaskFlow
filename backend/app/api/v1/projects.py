import uuid
from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.deps import ProjectCtx, WorkspaceCtx, project_ctx, workspace_ctx
from app.models import Priority, ProjectStatus, TaskStatus
from app.schemas.common import Page
from app.schemas.task import TaskCreate, TaskOut
from app.schemas.workspace import (
    ActivityOut,
    ProjectCreate,
    ProjectMemberAdd,
    ProjectOut,
    ProjectUpdate,
)
from app.services.project_service import ProjectService
from app.services.task_service import TaskService

router = APIRouter(prefix="/workspaces/{workspace_id}/projects", tags=["projects"])


@router.get("", response_model=Page[ProjectOut])
def list_projects(
    status: ProjectStatus | None = None,
    q: str | None = Query(None, max_length=100),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: WorkspaceCtx = Depends(workspace_ctx),
):
    return ProjectService(ctx.db).list(ctx, status=status, q=q, page=page, page_size=page_size)


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(data: ProjectCreate, ctx: WorkspaceCtx = Depends(workspace_ctx)):
    return ProjectService(ctx.db).create(ctx, data)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(pctx: ProjectCtx = Depends(project_ctx)):
    return ProjectService(pctx.ws.db).to_out(pctx.project)


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(data: ProjectUpdate, pctx: ProjectCtx = Depends(project_ctx)):
    return ProjectService(pctx.ws.db).update(pctx, data)


@router.delete("/{project_id}", status_code=204)
def delete_project(pctx: ProjectCtx = Depends(project_ctx)):
    ProjectService(pctx.ws.db).delete(pctx)


@router.post("/{project_id}/members", response_model=ProjectOut, status_code=201)
def add_project_member(data: ProjectMemberAdd, pctx: ProjectCtx = Depends(project_ctx)):
    return ProjectService(pctx.ws.db).add_member(pctx, data.user_id)


@router.delete("/{project_id}/members/{user_id}", response_model=ProjectOut)
def remove_project_member(user_id: uuid.UUID, pctx: ProjectCtx = Depends(project_ctx)):
    return ProjectService(pctx.ws.db).remove_member(pctx, user_id)


@router.get("/{project_id}/activity", response_model=Page[ActivityOut])
def project_activity(
    page: int = Query(1, ge=1),
    page_size: int = Query(30, ge=1, le=100),
    pctx: ProjectCtx = Depends(project_ctx),
):
    return ProjectService(pctx.ws.db).activity(pctx.ws, pctx.project.id, page, page_size)


# --- tasks within a project ---------------------------------------------------------
@router.get("/{project_id}/board", response_model=dict[str, list[TaskOut]])
def board(pctx: ProjectCtx = Depends(project_ctx)):
    """All tasks grouped by column, ordered by position. One request renders the board."""
    return TaskService(pctx.ws.db).board(pctx)


@router.get("/{project_id}/tasks", response_model=Page[TaskOut])
def list_tasks(
    assignee_id: uuid.UUID | None = None,
    unassigned: bool = False,
    status: list[TaskStatus] = Query(default=[]),
    priority: list[Priority] = Query(default=[]),
    label_id: uuid.UUID | None = None,
    due_before: date | None = None,
    due_after: date | None = None,
    overdue: bool = False,
    q: str | None = Query(None, max_length=100),
    sort: str = Query("position", pattern="^(created_at|updated_at|due_date|title|priority|position)$"),
    order: str = Query("asc", pattern="^(asc|desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    pctx: ProjectCtx = Depends(project_ctx),
):
    svc = TaskService(pctx.ws.db)
    filters = svc.filters_for_project(
        pctx, assignee_id=assignee_id, unassigned=unassigned, statuses=status, priorities=priority,
        label_id=label_id, due_before=due_before, due_after=due_after, overdue=overdue, q=q,
        sort=sort, order=order,
    )
    return svc.list(filters, page, page_size)


@router.post("/{project_id}/tasks", response_model=TaskOut, status_code=201)
def create_task(data: TaskCreate, pctx: ProjectCtx = Depends(project_ctx)):
    return TaskService(pctx.ws.db).create(pctx, data)

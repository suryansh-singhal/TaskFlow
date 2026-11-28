"""Dependency injection: authentication and resource-level authorization.

Every resource route resolves its tenant through these dependencies, so a user
who is not a member of a workspace gets a 404 for anything inside it - the
existence of other tenants' resources is never revealed.
"""

import uuid
from dataclasses import dataclass

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core import security
from app.core.denylist import is_revoked
from app.core.exceptions import ForbiddenError, NotFoundError, UnauthorizedError
from app.db.session import get_db
from app.models import Project, Task, User, Workspace, WorkspaceMember, WorkspaceRole
from app.repositories.project_repo import ProjectRepository
from app.repositories.task_repo import TaskRepository
from app.repositories.workspace_repo import WorkspaceRepository

bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    token_jti: str
    token_exp: int


def get_auth_context(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> AuthContext:
    if creds is None:
        raise UnauthorizedError("Not authenticated")
    try:
        payload = security.decode_token(creds.credentials, "access")
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError):
        raise UnauthorizedError("Invalid or expired token")
    if is_revoked(payload["jti"]):
        raise UnauthorizedError("Token has been revoked")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Invalid or expired token")
    return AuthContext(user=user, token_jti=payload["jti"], token_exp=int(payload["exp"]))


def get_current_user(ctx: AuthContext = Depends(get_auth_context)) -> User:
    return ctx.user


# --- workspace / project / task scoped context ---------------------------------


@dataclass
class WorkspaceCtx:
    db: Session
    user: User
    workspace: Workspace
    membership: WorkspaceMember

    @property
    def role(self) -> WorkspaceRole:
        return self.membership.role

    @property
    def is_admin(self) -> bool:
        return self.role in (WorkspaceRole.OWNER, WorkspaceRole.ADMIN)

    @property
    def is_owner(self) -> bool:
        return self.role == WorkspaceRole.OWNER

    def require_admin(self) -> None:
        if not self.is_admin:
            raise ForbiddenError("Admin or owner role required")

    def require_owner(self) -> None:
        if not self.is_owner:
            raise ForbiddenError("Only the workspace owner can do this")


def workspace_ctx(
    workspace_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceCtx:
    repo = WorkspaceRepository(db)
    membership = repo.get_membership(workspace_id, user.id)
    ws = repo.get(workspace_id) if membership else None
    if membership is None or ws is None:
        raise NotFoundError("Workspace not found")
    return WorkspaceCtx(db=db, user=user, workspace=ws, membership=membership)


@dataclass
class ProjectCtx:
    ws: WorkspaceCtx
    project: Project

    @property
    def is_project_member(self) -> bool:
        return any(m.user_id == self.ws.user.id for m in self.project.members)

    def require_can_work(self) -> None:
        """Contributors: workspace admins/owners and project members."""
        if not (self.ws.is_admin or self.is_project_member):
            raise ForbiddenError("You must be a member of this project")

    def require_can_manage(self) -> None:
        """Project settings/membership: admins/owners or the project's creator."""
        if not (self.ws.is_admin or self.project.created_by == self.ws.user.id):
            raise ForbiddenError("Only workspace admins or the project creator can do this")


def project_ctx(
    project_id: uuid.UUID,
    ws: WorkspaceCtx = Depends(workspace_ctx),
) -> ProjectCtx:
    # workspace_id in the query is what prevents cross-tenant access by guessing IDs.
    project = ProjectRepository(ws.db).get(project_id, ws.workspace.id)
    if project is None:
        raise NotFoundError("Project not found")
    return ProjectCtx(ws=ws, project=project)


@dataclass
class TaskCtx:
    project: ProjectCtx
    task: Task

    @property
    def ws(self) -> WorkspaceCtx:
        return self.project.ws


def task_ctx(
    task_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskCtx:
    """Resolve /tasks/{task_id} -> task -> workspace and verify membership."""
    task = TaskRepository(db).get(task_id)
    if task is None:
        raise NotFoundError("Task not found")
    wrepo = WorkspaceRepository(db)
    membership = wrepo.get_membership(task.workspace_id, user.id)
    if membership is None:
        raise NotFoundError("Task not found")
    ws = WorkspaceCtx(
        db=db, user=user, workspace=wrepo.get(task.workspace_id), membership=membership
    )
    project = ProjectRepository(db).get(task.project_id, task.workspace_id)
    return TaskCtx(project=ProjectCtx(ws=ws, project=project), task=task)

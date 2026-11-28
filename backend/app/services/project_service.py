import re
import uuid

from sqlalchemy.orm import Session

from app.api.deps import ProjectCtx, WorkspaceCtx
from app.core.exceptions import ConflictError, NotFoundError, ValidationFailure
from app.models import NotificationType, Project, ProjectStatus
from app.repositories.misc_repo import ActivityRepository
from app.repositories.project_repo import ProjectRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.common import Page
from app.schemas.workspace import ActivityOut, ProjectCreate, ProjectOut, ProjectUpdate
from app.services.common import emit_project, notify, record_activity


def make_key(name: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", name)
    key = "".join(w[0] for w in words[:4]).upper() if len(words) > 1 else (words[0][:4].upper() if words else "PRJ")
    if not key[0].isalpha():
        key = "P" + key
    return key[:8]


class ProjectService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = ProjectRepository(db)
        self.wrepo = WorkspaceRepository(db)

    def _ensure_workspace_members(self, workspace_id: uuid.UUID, user_ids: list[uuid.UUID]) -> None:
        for uid in set(user_ids):
            if not self.wrepo.get_membership(workspace_id, uid):
                raise ValidationFailure("All project members must belong to the workspace")

    def to_out(self, project: Project, counts: dict | None = None) -> ProjectOut:
        if counts is None:
            counts = self.repo.task_counts([project.id])
        total, done = counts.get(project.id, (0, 0))
        out = ProjectOut.model_validate(project)
        out.total_tasks, out.done_tasks = total, done
        return out

    # --- CRUD -----------------------------------------------------------
    def create(self, ctx: WorkspaceCtx, data: ProjectCreate) -> ProjectOut:
        ws_id = ctx.workspace.id
        key = (data.key or make_key(data.name)).upper()
        if data.key and self.repo.key_exists(ws_id, key):
            raise ConflictError(f"Project key {key} is already used in this workspace")
        base, n = key, 1
        while self.repo.key_exists(ws_id, key):
            n += 1
            key = f"{base[: 8 - len(str(n))]}{n}"

        member_ids = set(data.member_ids) | {ctx.user.id}
        self._ensure_workspace_members(ws_id, list(member_ids))
        project = self.repo.create(
            workspace_id=ws_id, name=data.name.strip(), key=key, description=data.description,
            status=data.status, priority=data.priority, deadline=data.deadline, created_by=ctx.user.id,
        )
        for uid in member_ids:
            self.repo.add_member(project.id, uid)
            notify(
                self.db, recipient_id=uid, actor_id=ctx.user.id, type=NotificationType.SYSTEM,
                title=f"You were added to {project.name}", workspace_id=ws_id, project_id=project.id,
            )
        record_activity(
            self.db, workspace_id=ws_id, project_id=project.id, actor_id=ctx.user.id,
            action="project.created", summary=f"{ctx.user.full_name} created project {project.name}",
        )
        self.db.refresh(project)
        return self.to_out(project)

    def list(
        self, ctx: WorkspaceCtx, *, status: ProjectStatus | None, q: str | None, page: int, page_size: int
    ) -> Page[ProjectOut]:
        rows, total = self.repo.list(
            ctx.workspace.id, status=status, q=q, offset=(page - 1) * page_size, limit=page_size
        )
        counts = self.repo.task_counts([p.id for p in rows])
        return Page(items=[self.to_out(p, counts) for p in rows], total=total, page=page, page_size=page_size)

    def update(self, pctx: ProjectCtx, data: ProjectUpdate) -> ProjectOut:
        pctx.require_can_manage()
        project = pctx.project
        changes = data.model_dump(exclude_unset=True)
        for field, value in changes.items():
            if field in ("name", "status", "priority") and value is None:
                continue
            setattr(project, field, value)
        self.db.flush()
        record_activity(
            self.db, workspace_id=project.workspace_id, project_id=project.id, actor_id=pctx.ws.user.id,
            action="project.updated",
            summary=f"{pctx.ws.user.full_name} updated project {project.name}",
            meta={"fields": sorted(changes)},
        )
        emit_project(self.db, project.id, "project.updated", pctx.ws.user.id)
        return self.to_out(project)

    def delete(self, pctx: ProjectCtx) -> None:
        pctx.require_can_manage()
        self.repo.delete(pctx.project)

    # --- members --------------------------------------------------------
    def add_member(self, pctx: ProjectCtx, user_id: uuid.UUID) -> ProjectOut:
        pctx.require_can_manage()
        self._ensure_workspace_members(pctx.project.workspace_id, [user_id])
        if self.repo.get_member(pctx.project.id, user_id):
            raise ConflictError("Already a project member")
        self.repo.add_member(pctx.project.id, user_id)
        notify(
            self.db, recipient_id=user_id, actor_id=pctx.ws.user.id, type=NotificationType.SYSTEM,
            title=f"You were added to {pctx.project.name}",
            workspace_id=pctx.project.workspace_id, project_id=pctx.project.id,
        )
        self.db.refresh(pctx.project)
        return self.to_out(pctx.project)

    def remove_member(self, pctx: ProjectCtx, user_id: uuid.UUID) -> ProjectOut:
        pctx.require_can_manage()
        member = self.repo.get_member(pctx.project.id, user_id)
        if member is None:
            raise NotFoundError("Not a project member")
        self.repo.remove_member(member)
        self.db.refresh(pctx.project)
        return self.to_out(pctx.project)

    # --- activity -------------------------------------------------------
    def activity(self, ctx: WorkspaceCtx, project_id: uuid.UUID | None, page: int, page_size: int) -> Page[ActivityOut]:
        rows, total = ActivityRepository(self.db).list(
            workspace_id=ctx.workspace.id, project_id=project_id,
            offset=(page - 1) * page_size, limit=page_size,
        )
        return Page(items=[ActivityOut.model_validate(r) for r in rows], total=total, page=page, page_size=page_size)

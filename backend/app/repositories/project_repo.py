from __future__ import annotations

import uuid
from uuid import uuid4

from sqlalchemy import case, func, select, update
from sqlalchemy.orm import Session, selectinload

from app.models import Project, ProjectMember, ProjectStatus, Task, TaskStatus


class ProjectRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, project_id: uuid.UUID, workspace_id: uuid.UUID | None = None) -> Project | None:
        stmt = select(Project).where(Project.id == project_id).options(selectinload(Project.members))
        if workspace_id is not None:
            stmt = stmt.where(Project.workspace_id == workspace_id)
        return self.db.scalar(stmt)

    def key_exists(self, workspace_id: uuid.UUID, key: str) -> bool:
        return (
            self.db.scalar(
                select(func.count())
                .select_from(Project)
                .where(Project.workspace_id == workspace_id, Project.key == key)
            )
            > 0
        )

    def create(self, **kw) -> Project:
        p = Project(**kw)
        self.db.add(p)
        self.db.flush()
        return p

    def delete(self, project: Project) -> None:
        self.db.delete(project)
        self.db.flush()

    def list(
        self, workspace_id: uuid.UUID, *, status: ProjectStatus | None = None,
        q: str | None = None, offset: int = 0, limit: int = 20,
    ) -> tuple[list[Project], int]:
        where = [Project.workspace_id == workspace_id]
        if status:
            where.append(Project.status == status)
        if q:
            where.append(Project.name.ilike(f"%{_escape_like(q)}%", escape="\\"))
        total = self.db.scalar(select(func.count()).select_from(Project).where(*where)) or 0
        rows = list(
            self.db.scalars(
                select(Project)
                .where(*where)
                .options(selectinload(Project.members))
                .order_by(Project.created_at.desc())
                .offset(offset)
                .limit(limit)
            ).unique()
        )
        return rows, total

    def task_counts(self, project_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple[int, int]]:
        """One grouped query for all projects (avoids N+1)."""
        if not project_ids:
            return {}
        rows = self.db.execute(
            select(
                Task.project_id,
                func.count(Task.id),
                func.sum(case((Task.status == TaskStatus.DONE, 1), else_=0)),
            )
            .where(Task.project_id.in_(project_ids))
            .group_by(Task.project_id)
        ).all()
        return {pid: (int(total), int(done or 0)) for pid, total, done in rows}

    def next_task_number(self, project_id: uuid.UUID) -> int:
        """Atomic per-project counter (row-level UPDATE ... RETURNING semantics via flush)."""
        self.db.execute(
            update(Project).where(Project.id == project_id).values(task_counter=Project.task_counter + 1)
        )
        return self.db.scalar(select(Project.task_counter).where(Project.id == project_id))

    # --- members --------------------------------------------------------
    def get_member(self, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember | None:
        return self.db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
            )
        )

    def add_member(self, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember:
        m = ProjectMember(project_id=project_id, user_id=user_id)
        self.db.add(m)
        self.db.flush()
        return m

    def remove_member(self, member: ProjectMember) -> None:
        self.db.delete(member)
        self.db.flush()

    def project_ids_for_user(self, workspace_id: uuid.UUID, user_id: uuid.UUID) -> list[uuid.UUID]:
        return list(
            self.db.scalars(
                select(ProjectMember.project_id)
                .join(Project, Project.id == ProjectMember.project_id)
                .where(Project.workspace_id == workspace_id, ProjectMember.user_id == user_id)
            )
        )


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

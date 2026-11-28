from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    Comment,
    Priority,
    Subtask,
    Task,
    TaskDependency,
    TaskLabel,
    TaskStatus,
)

PRIORITY_RANK = case(
    (Task.priority == Priority.CRITICAL, 4),
    (Task.priority == Priority.HIGH, 3),
    (Task.priority == Priority.MEDIUM, 2),
    else_=1,
)

SORT_COLUMNS = {
    "created_at": Task.created_at,
    "updated_at": Task.updated_at,
    "due_date": Task.due_date,
    "title": Task.title,
    "position": Task.position,
    "priority": PRIORITY_RANK,
}


@dataclass
class TaskFilters:
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    project_ids: list[uuid.UUID] | None = None
    assignee_id: uuid.UUID | None = None
    unassigned: bool = False
    statuses: list[TaskStatus] = field(default_factory=list)
    priorities: list[Priority] = field(default_factory=list)
    label_id: uuid.UUID | None = None
    due_before: date | None = None
    due_after: date | None = None
    overdue: bool = False
    q: str | None = None
    sort: str = "position"
    order: str = "asc"


def escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class TaskRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, task_id: uuid.UUID) -> Task | None:
        return self.db.get(Task, task_id)

    def add(self, task: Task) -> Task:
        self.db.add(task)
        self.db.flush()
        return task

    def delete(self, task: Task) -> None:
        self.db.delete(task)
        self.db.flush()

    def _apply(self, stmt, f: TaskFilters):
        stmt = stmt.where(Task.workspace_id == f.workspace_id)  # tenant isolation, always
        if f.project_id:
            stmt = stmt.where(Task.project_id == f.project_id)
        if f.project_ids is not None:
            stmt = stmt.where(Task.project_id.in_(f.project_ids))
        if f.assignee_id:
            stmt = stmt.where(Task.assignee_id == f.assignee_id)
        if f.unassigned:
            stmt = stmt.where(Task.assignee_id.is_(None))
        if f.statuses:
            stmt = stmt.where(Task.status.in_(f.statuses))
        if f.priorities:
            stmt = stmt.where(Task.priority.in_(f.priorities))
        if f.label_id:
            stmt = stmt.where(
                Task.id.in_(select(TaskLabel.task_id).where(TaskLabel.label_id == f.label_id))
            )
        if f.due_before:
            stmt = stmt.where(Task.due_date <= f.due_before)
        if f.due_after:
            stmt = stmt.where(Task.due_date >= f.due_after)
        if f.overdue:
            stmt = stmt.where(Task.due_date < date.today(), Task.status != TaskStatus.DONE)
        if f.q:
            like = f"%{escape_like(f.q)}%"
            stmt = stmt.where(
                or_(Task.title.ilike(like, escape="\\"), Task.description.ilike(like, escape="\\"))
            )
        return stmt

    def list(self, f: TaskFilters, offset: int = 0, limit: int = 50) -> tuple[list[Task], int]:
        total = self.db.scalar(self._apply(select(func.count()).select_from(Task), f)) or 0
        col = SORT_COLUMNS.get(f.sort, Task.position)
        ordering = col.desc() if f.order == "desc" else col.asc()
        # Nulls last for due_date, stable tie-break on id.
        stmt = self._apply(select(Task), f).order_by(ordering.nulls_last(), Task.id).offset(offset).limit(limit)
        return list(self.db.scalars(stmt).unique()), total

    def board(self, project_id: uuid.UUID, workspace_id: uuid.UUID) -> list[Task]:
        return list(
            self.db.scalars(
                select(Task)
                .where(Task.project_id == project_id, Task.workspace_id == workspace_id)
                .order_by(Task.status, Task.position)
            ).unique()
        )

    # --- aggregates used to build TaskOut without N+1 -------------------
    def comment_counts(self, task_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not task_ids:
            return {}
        rows = self.db.execute(
            select(Comment.task_id, func.count(Comment.id))
            .where(Comment.task_id.in_(task_ids))
            .group_by(Comment.task_id)
        ).all()
        return {tid: int(c) for tid, c in rows}

    def blocked_ids(self, task_ids: list[uuid.UUID]) -> set[uuid.UUID]:
        """Tasks that have at least one unfinished blocker."""
        if not task_ids:
            return set()
        blocker = Task.__table__.alias("blocker")
        rows = self.db.execute(
            select(TaskDependency.task_id)
            .join(blocker, blocker.c.id == TaskDependency.depends_on_id)
            .where(TaskDependency.task_id.in_(task_ids), blocker.c.status != TaskStatus.DONE.value)
            .distinct()
        ).all()
        return {r[0] for r in rows}

    # --- ordering -------------------------------------------------------
    def position_between(
        self, project_id: uuid.UUID, status: TaskStatus,
        before_id: uuid.UUID | None, after_id: uuid.UUID | None, exclude_id: uuid.UUID,
    ) -> float:
        """Fractional indexing. `before_id` is the card that will sit above the
        moved task, `after_id` the card below it."""

        def pos(tid):
            if tid is None:
                return None
            return self.db.scalar(
                select(Task.position).where(
                    Task.id == tid, Task.project_id == project_id, Task.status == status
                )
            )

        above, below = pos(before_id), pos(after_id)
        if above is not None and below is not None:
            if below - above < 1e-6:  # precision exhausted, renumber the column
                self._renumber(project_id, status)
                above, below = pos(before_id), pos(after_id)
            return (above + below) / 2
        if above is not None:
            return above + 1024
        if below is not None:
            return below - 1024
        last = self.db.scalar(
            select(func.max(Task.position)).where(
                Task.project_id == project_id, Task.status == status, Task.id != exclude_id
            )
        )
        return (last or 0) + 1024

    def _renumber(self, project_id: uuid.UUID, status: TaskStatus) -> None:
        tasks = list(
            self.db.scalars(
                select(Task).where(Task.project_id == project_id, Task.status == status).order_by(Task.position)
            ).unique()
        )
        for i, t in enumerate(tasks, start=1):
            t.position = i * 1024.0
        self.db.flush()

    def max_position(self, project_id: uuid.UUID, status: TaskStatus) -> float:
        return (
            self.db.scalar(
                select(func.max(Task.position)).where(Task.project_id == project_id, Task.status == status)
            )
            or 0
        )

    # --- dependencies ---------------------------------------------------
    def get_dependency(self, task_id: uuid.UUID, depends_on_id: uuid.UUID) -> TaskDependency | None:
        return self.db.get(TaskDependency, (task_id, depends_on_id))

    def add_dependency(self, task_id: uuid.UUID, depends_on_id: uuid.UUID) -> None:
        self.db.add(TaskDependency(task_id=task_id, depends_on_id=depends_on_id))
        self.db.flush()

    def remove_dependency(self, dep: TaskDependency) -> None:
        self.db.delete(dep)
        self.db.flush()

    def blockers_of(self, task_id: uuid.UUID) -> list[Task]:
        return list(
            self.db.scalars(
                select(Task)
                .join(TaskDependency, TaskDependency.depends_on_id == Task.id)
                .where(TaskDependency.task_id == task_id)
            ).unique()
        )

    def blocked_by_me(self, task_id: uuid.UUID) -> list[Task]:
        return list(
            self.db.scalars(
                select(Task)
                .join(TaskDependency, TaskDependency.task_id == Task.id)
                .where(TaskDependency.depends_on_id == task_id)
            ).unique()
        )

    def blocker_ids(self, task_id: uuid.UUID) -> list[uuid.UUID]:
        return list(
            self.db.scalars(select(TaskDependency.depends_on_id).where(TaskDependency.task_id == task_id))
        )

    # --- subtasks -------------------------------------------------------
    def get_subtask(self, subtask_id: uuid.UUID, task_id: uuid.UUID) -> Subtask | None:
        return self.db.scalar(select(Subtask).where(Subtask.id == subtask_id, Subtask.task_id == task_id))

    def add_subtask(self, task_id: uuid.UUID, title: str) -> Subtask:
        last = self.db.scalar(select(func.max(Subtask.position)).where(Subtask.task_id == task_id)) or 0
        st = Subtask(task_id=task_id, title=title, position=last + 1024)
        self.db.add(st)
        self.db.flush()
        return st

    def delete_subtask(self, st: Subtask) -> None:
        self.db.delete(st)
        self.db.flush()

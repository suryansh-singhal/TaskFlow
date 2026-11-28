from __future__ import annotations

import uuid
from collections import deque

from sqlalchemy.orm import Session

from app.api.deps import ProjectCtx, TaskCtx, WorkspaceCtx
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationFailure
from app.db.base import utcnow
from app.models import NotificationType, Task, TaskLabel, TaskStatus
from app.repositories.project_repo import ProjectRepository
from app.repositories.task_repo import TaskFilters, TaskRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.common import Page
from app.schemas.task import (
    SubtaskCreate,
    SubtaskOut,
    SubtaskUpdate,
    TaskBrief,
    TaskCreate,
    TaskDetail,
    TaskMove,
    TaskOut,
    TaskUpdate,
)
from app.schemas.workspace import LabelOut
from app.services.common import emit_project, notify, record_activity

BOARD_COLUMNS = [s.value for s in TaskStatus]


class TaskService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = TaskRepository(db)
        self.projects = ProjectRepository(db)
        self.wrepo = WorkspaceRepository(db)

    # ------------------------------------------------------------------ views
    def _out(self, t: Task, comments: dict, blocked: set) -> TaskOut:
        return TaskOut(
            id=t.id, workspace_id=t.workspace_id, project_id=t.project_id, number=t.number,
            title=t.title, description=t.description, status=t.status, priority=t.priority,
            due_date=t.due_date, position=t.position, assignee=t.assignee, reporter=t.reporter,
            labels=[LabelOut.model_validate(tl.label) for tl in t.labels],
            subtasks_total=len(t.subtasks), subtasks_done=sum(1 for s in t.subtasks if s.is_done),
            comment_count=comments.get(t.id, 0), is_blocked=t.id in blocked,
            completed_at=t.completed_at, created_at=t.created_at, updated_at=t.updated_at,
        )

    def to_outs(self, tasks: list[Task]) -> list[TaskOut]:
        ids = [t.id for t in tasks]
        comments, blocked = self.repo.comment_counts(ids), self.repo.blocked_ids(ids)
        return [self._out(t, comments, blocked) for t in tasks]

    def to_out(self, task: Task) -> TaskOut:
        return self.to_outs([task])[0]

    def detail(self, task: Task) -> TaskDetail:
        base = self.to_out(task)
        return TaskDetail(
            **base.model_dump(),
            subtasks=[SubtaskOut.model_validate(s) for s in task.subtasks],
            blocked_by=[TaskBrief.model_validate(t) for t in self.repo.blockers_of(task.id)],
            blocking=[TaskBrief.model_validate(t) for t in self.repo.blocked_by_me(task.id)],
        )

    def board(self, pctx: ProjectCtx) -> dict[str, list[TaskOut]]:
        tasks = self.repo.board(pctx.project.id, pctx.ws.workspace.id)
        outs = self.to_outs(tasks)
        columns: dict[str, list[TaskOut]] = {c: [] for c in BOARD_COLUMNS}
        for o in outs:
            columns[o.status.value].append(o)
        return columns

    def list(self, filters: TaskFilters, page: int, page_size: int) -> Page[TaskOut]:
        rows, total = self.repo.list(filters, offset=(page - 1) * page_size, limit=page_size)
        return Page(items=self.to_outs(rows), total=total, page=page, page_size=page_size)

    # -------------------------------------------------------------- validation
    def _check_assignee(self, pctx: ProjectCtx, assignee_id: uuid.UUID | None) -> None:
        if assignee_id is None:
            return
        if not self.projects.get_member(pctx.project.id, assignee_id):
            raise ValidationFailure("Assignee must be a member of the project")

    def _labels(self, workspace_id: uuid.UUID, label_ids: list[uuid.UUID]):
        labels = self.wrepo.labels_by_ids(workspace_id, list(set(label_ids)))
        if len(labels) != len(set(label_ids)):
            raise ValidationFailure("One or more labels do not exist in this workspace")
        return labels

    def _key(self, pctx: ProjectCtx, task: Task) -> str:
        return f"{pctx.project.key}-{task.number}"

    # ------------------------------------------------------------------- CRUD
    def create(self, pctx: ProjectCtx, data: TaskCreate) -> TaskOut:
        pctx.require_can_work()
        self._check_assignee(pctx, data.assignee_id)
        labels = self._labels(pctx.ws.workspace.id, data.label_ids)
        project, user = pctx.project, pctx.ws.user

        task = self.repo.add(
            Task(
                workspace_id=project.workspace_id, project_id=project.id,
                number=self.projects.next_task_number(project.id),
                title=data.title.strip(), description=data.description, status=data.status,
                priority=data.priority, due_date=data.due_date, assignee_id=data.assignee_id,
                reporter_id=user.id,
                position=self.repo.max_position(project.id, data.status) + 1024,
                completed_at=utcnow() if data.status == TaskStatus.DONE else None,
            )
        )
        for label in labels:
            self.db.add(TaskLabel(task_id=task.id, label_id=label.id))
        self.db.flush()
        self.db.refresh(task)

        key = self._key(pctx, task)
        record_activity(
            self.db, workspace_id=task.workspace_id, project_id=project.id, task_id=task.id,
            actor_id=user.id, action="task.created", summary=f"{user.full_name} created {key} {task.title}",
        )
        if task.assignee_id:
            self._notify_assigned(pctx, task)
        emit_project(self.db, project.id, "task.created", user.id, task_id=task.id)
        return self.to_out(task)

    def update(self, tctx: TaskCtx, data: TaskUpdate) -> TaskDetail:
        pctx = tctx.project
        pctx.require_can_work()
        task, user = tctx.task, pctx.ws.user
        changes = data.model_dump(exclude_unset=True)
        summaries: list[str] = []

        if "title" in changes and changes["title"] is not None:
            task.title = changes["title"].strip()
            summaries.append("title")
        if "description" in changes:
            task.description = changes["description"]
            summaries.append("description")
        if "priority" in changes and changes["priority"] is not None:
            task.priority = changes["priority"]
            summaries.append(f"priority to {task.priority.value}")
        if "due_date" in changes:
            task.due_date = changes["due_date"]
            summaries.append("due date")
        if "assignee_id" in changes and changes["assignee_id"] != task.assignee_id:
            self._check_assignee(pctx, changes["assignee_id"])
            task.assignee_id = changes["assignee_id"]
            self.db.flush()
            self.db.refresh(task)
            summaries.append("assignee")
            if task.assignee_id:
                self._notify_assigned(pctx, task)
        if changes.get("label_ids") is not None:
            labels = self._labels(pctx.ws.workspace.id, changes["label_ids"])
            task.labels.clear()
            self.db.flush()
            for label in labels:
                task.labels.append(TaskLabel(task_id=task.id, label_id=label.id))
            summaries.append("labels")

        self.db.flush()
        self.db.refresh(task)
        if summaries:
            record_activity(
                self.db, workspace_id=task.workspace_id, project_id=task.project_id, task_id=task.id,
                actor_id=user.id, action="task.updated",
                summary=f"{user.full_name} updated {self._key(pctx, task)}: {', '.join(summaries)}",
                meta={"fields": sorted(changes)},
            )
            emit_project(self.db, task.project_id, "task.updated", user.id, task_id=task.id)
        return self.detail(task)

    def move(self, tctx: TaskCtx, data: TaskMove) -> TaskOut:
        pctx = tctx.project
        pctx.require_can_work()
        task, user = tctx.task, pctx.ws.user
        old_status = task.status

        if data.status == TaskStatus.DONE and old_status != TaskStatus.DONE:
            if self.repo.blocked_ids([task.id]):
                raise ValidationFailure("This task is blocked by unfinished tasks")

        task.position = self.repo.position_between(
            task.project_id, data.status, data.before_id, data.after_id, exclude_id=task.id
        )
        task.status = data.status
        task.completed_at = utcnow() if data.status == TaskStatus.DONE else None
        self.db.flush()
        self.db.refresh(task)

        if old_status != data.status:
            record_activity(
                self.db, workspace_id=task.workspace_id, project_id=task.project_id, task_id=task.id,
                actor_id=user.id, action="task.moved",
                summary=f"{user.full_name} moved {self._key(pctx, task)} from "
                f"{old_status.value.replace('_', ' ')} to {data.status.value.replace('_', ' ')}",
                meta={"from": old_status.value, "to": data.status.value},
            )
        emit_project(self.db, task.project_id, "task.moved", user.id, task_id=task.id)
        return self.to_out(task)

    def delete(self, tctx: TaskCtx) -> None:
        pctx = tctx.project
        pctx.require_can_work()
        task, user = tctx.task, pctx.ws.user
        if not (pctx.ws.is_admin or task.reporter_id == user.id):
            raise ForbiddenError("Only admins or the task's reporter can delete it")
        summary = f"{user.full_name} deleted {self._key(pctx, task)} {task.title}"
        project_id, ws_id, tid = task.project_id, task.workspace_id, task.id
        self.repo.delete(task)
        # task_id is NULL here on purpose: the task row (and its logs) are gone.
        record_activity(
            self.db, workspace_id=ws_id, project_id=project_id, actor_id=user.id,
            action="task.deleted", summary=summary,
        )
        emit_project(self.db, project_id, "task.deleted", user.id, task_id=tid)

    def _notify_assigned(self, pctx: ProjectCtx, task: Task) -> None:
        notify(
            self.db, recipient_id=task.assignee_id, actor_id=pctx.ws.user.id,
            type=NotificationType.ASSIGNMENT,
            title=f"{pctx.ws.user.full_name} assigned you {self._key(pctx, task)}",
            body=task.title, workspace_id=task.workspace_id, task_id=task.id, project_id=task.project_id,
        )

    # ------------------------------------------------------------ dependencies
    def add_dependency(self, tctx: TaskCtx, depends_on_id: uuid.UUID) -> TaskDetail:
        tctx.project.require_can_work()
        task = tctx.task
        if depends_on_id == task.id:
            raise ValidationFailure("A task cannot depend on itself")
        other = self.repo.get(depends_on_id)
        if other is None or other.workspace_id != task.workspace_id:
            raise NotFoundError("Task not found")
        if self.repo.get_dependency(task.id, other.id):
            raise ConflictError("Dependency already exists")
        if self._reaches(other.id, task.id):
            raise ConflictError("This dependency would create a cycle")
        self.repo.add_dependency(task.id, other.id)
        emit_project(self.db, task.project_id, "task.updated", tctx.ws.user.id, task_id=task.id)
        return self.detail(task)

    def _reaches(self, start: uuid.UUID, target: uuid.UUID) -> bool:
        """Does following 'blocked by' edges from `start` ever reach `target`?"""
        seen, queue = {start}, deque([start])
        while queue:
            for nxt in self.repo.blocker_ids(queue.popleft()):
                if nxt == target:
                    return True
                if nxt not in seen:
                    seen.add(nxt)
                    queue.append(nxt)
        return False

    def remove_dependency(self, tctx: TaskCtx, depends_on_id: uuid.UUID) -> TaskDetail:
        tctx.project.require_can_work()
        dep = self.repo.get_dependency(tctx.task.id, depends_on_id)
        if dep is None:
            raise NotFoundError("Dependency not found")
        self.repo.remove_dependency(dep)
        emit_project(self.db, tctx.task.project_id, "task.updated", tctx.ws.user.id, task_id=tctx.task.id)
        return self.detail(tctx.task)

    # --------------------------------------------------------------- subtasks
    def add_subtask(self, tctx: TaskCtx, data: SubtaskCreate) -> SubtaskOut:
        tctx.project.require_can_work()
        st = self.repo.add_subtask(tctx.task.id, data.title.strip())
        emit_project(self.db, tctx.task.project_id, "task.updated", tctx.ws.user.id, task_id=tctx.task.id)
        return SubtaskOut.model_validate(st)

    def update_subtask(self, tctx: TaskCtx, subtask_id: uuid.UUID, data: SubtaskUpdate) -> SubtaskOut:
        tctx.project.require_can_work()
        st = self.repo.get_subtask(subtask_id, tctx.task.id)
        if st is None:
            raise NotFoundError("Subtask not found")
        for field, value in data.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(st, field, value)
        self.db.flush()
        emit_project(self.db, tctx.task.project_id, "task.updated", tctx.ws.user.id, task_id=tctx.task.id)
        return SubtaskOut.model_validate(st)

    def delete_subtask(self, tctx: TaskCtx, subtask_id: uuid.UUID) -> None:
        tctx.project.require_can_work()
        st = self.repo.get_subtask(subtask_id, tctx.task.id)
        if st is None:
            raise NotFoundError("Subtask not found")
        self.repo.delete_subtask(st)
        emit_project(self.db, tctx.task.project_id, "task.updated", tctx.ws.user.id, task_id=tctx.task.id)

    # ------------------------------------------------------------ list helpers
    def filters_for_project(self, pctx: ProjectCtx, **kw) -> TaskFilters:
        return TaskFilters(workspace_id=pctx.ws.workspace.id, project_id=pctx.project.id, **kw)

    def filters_for_workspace(self, ctx: WorkspaceCtx, **kw) -> TaskFilters:
        return TaskFilters(workspace_id=ctx.workspace.id, **kw)

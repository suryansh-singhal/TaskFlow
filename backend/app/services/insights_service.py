"""Read-only aggregates: dashboard analytics, global search, notifications."""

import uuid
from datetime import date, timedelta

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import WorkspaceCtx
from app.models import Project, ProjectStatus, Task, TaskStatus, User, WorkspaceMember
from app.repositories.misc_repo import NotificationRepository
from app.repositories.task_repo import escape_like
from app.schemas.analytics import CountBucket, DashboardOut, MemberStat, ProjectProgress
from app.schemas.auth import UserBrief
from app.schemas.common import Page
from app.schemas.task import NotificationOut, SearchResults, TaskBrief


class InsightsService:
    def __init__(self, db: Session):
        self.db = db

    def dashboard(self, ctx: WorkspaceCtx, project_id: uuid.UUID | None = None) -> DashboardOut:
        ws_id = ctx.workspace.id
        task_where = [Task.workspace_id == ws_id]
        if project_id:
            task_where.append(Task.project_id == project_id)
        today = date.today()

        done_case = case((Task.status == TaskStatus.DONE, 1), else_=0)
        overdue_case = case(((Task.due_date < today) & (Task.status != TaskStatus.DONE), 1), else_=0)
        total, done, overdue = self.db.execute(
            select(func.count(Task.id), func.coalesce(func.sum(done_case), 0), func.coalesce(func.sum(overdue_case), 0))
            .where(*task_where)
        ).one()

        proj_where = [Project.workspace_id == ws_id, Project.status != ProjectStatus.ARCHIVED]
        if project_id:
            proj_where.append(Project.id == project_id)
        total_projects = self.db.scalar(select(func.count(Project.id)).where(*proj_where)) or 0

        by_priority = self.db.execute(
            select(Task.priority, func.count(Task.id)).where(*task_where).group_by(Task.priority)
        ).all()
        by_status = self.db.execute(
            select(Task.status, func.count(Task.id)).where(*task_where).group_by(Task.status)
        ).all()

        progress_rows = self.db.execute(
            select(Project.id, Project.name, Project.key, func.count(Task.id), func.coalesce(func.sum(done_case), 0))
            .outerjoin(Task, Task.project_id == Project.id)
            .where(*proj_where)
            .group_by(Project.id, Project.name, Project.key)
            .order_by(Project.name)
        ).all()

        team_join = [Task.assignee_id == User.id, Task.workspace_id == ws_id]
        if project_id:
            team_join.append(Task.project_id == project_id)
        team_rows = self.db.execute(
            select(User.id, User.full_name, func.count(Task.id), func.coalesce(func.sum(done_case), 0))
            .join(WorkspaceMember, WorkspaceMember.user_id == User.id)
            .outerjoin(Task, and_(*team_join))
            .where(WorkspaceMember.workspace_id == ws_id)
            .group_by(User.id, User.full_name)
            .order_by(User.full_name)
        ).all()

        # Completed per day for the last 7 days (counted in Python: portable across DBs).
        since = date.today() - timedelta(days=6)
        completed = self.db.scalars(
            select(Task.completed_at).where(*task_where, Task.completed_at.is_not(None))
        ).all()
        per_day = {(since + timedelta(days=i)).isoformat(): 0 for i in range(7)}
        for dt in completed:
            k = dt.date().isoformat()
            if k in per_day:
                per_day[k] += 1

        return DashboardOut(
            total_projects=total_projects, total_tasks=total, completed_tasks=int(done),
            pending_tasks=total - int(done), overdue_tasks=int(overdue),
            by_priority=[CountBucket(key=p.value, count=c) for p, c in by_priority],
            by_status=[CountBucket(key=s.value, count=c) for s, c in by_status],
            project_progress=[
                ProjectProgress(project_id=pid, name=n, key=k, total=t, done=int(d), percent=round(100 * int(d) / t) if t else 0)
                for pid, n, k, t, d in progress_rows
            ],
            team=[MemberStat(user_id=u, full_name=n, assigned=a, completed=int(c)) for u, n, a, c in team_rows],
            completed_last_7_days=[CountBucket(key=k, count=v) for k, v in per_day.items()],
        )

    def search(self, ctx: WorkspaceCtx, q: str, limit: int = 8) -> SearchResults:
        like = f"%{escape_like(q)}%"
        ws_id = ctx.workspace.id
        tasks = self.db.scalars(
            select(Task)
            .where(Task.workspace_id == ws_id, or_(Task.title.ilike(like, escape="\\"), Task.description.ilike(like, escape="\\")))
            .order_by(Task.updated_at.desc()).limit(limit)
        ).unique()
        projects = self.db.scalars(
            select(Project).where(Project.workspace_id == ws_id, Project.name.ilike(like, escape="\\")).limit(limit)
        )
        members = self.db.scalars(
            select(User).join(WorkspaceMember, WorkspaceMember.user_id == User.id)
            .where(WorkspaceMember.workspace_id == ws_id,
                   or_(User.full_name.ilike(like, escape="\\"), User.email.ilike(like, escape="\\")))
            .limit(limit)
        )
        return SearchResults(
            tasks=[TaskBrief.model_validate(t) for t in tasks],
            projects=[{"id": str(p.id), "name": p.name, "key": p.key} for p in projects],
            members=[UserBrief.model_validate(u) for u in members],
        )

    # --- notifications --------------------------------------------------
    def notifications(self, user: User, unread_only: bool, page: int, page_size: int) -> Page[NotificationOut]:
        rows, total = NotificationRepository(self.db).list_for_user(
            user.id, unread_only=unread_only, offset=(page - 1) * page_size, limit=page_size
        )
        return Page(items=[NotificationOut.model_validate(n) for n in rows], total=total, page=page, page_size=page_size)

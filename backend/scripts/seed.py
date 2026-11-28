"""Seed realistic demo data.  Usage:  python -m scripts.seed

Creates 4 demo users, one workspace, 3 projects, labels, ~40 tasks with
subtasks/comments/dependencies. Idempotent: does nothing if demo data exists.
Refuses to run when ENVIRONMENT=production.
"""

import random
import sys
from datetime import date, timedelta

from app.api.deps import ProjectCtx, TaskCtx, WorkspaceCtx
from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_sessionmaker
from app.models import Priority, ProjectStatus, TaskStatus, WorkspaceRole
from app.repositories.user_repo import UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.task import CommentCreate, SubtaskCreate, TaskCreate, TaskMove
from app.schemas.workspace import LabelCreate, ProjectCreate, WorkspaceCreate
from app.services.collab_service import CollabService
from app.services.project_service import ProjectService
from app.services.task_service import TaskService
from app.services.workspace_service import WorkspaceService

DEMO_PASSWORD = "Password123!"
USERS = [
    ("alice@taskflow.dev", "Alice Johnson", "Engineering Manager", WorkspaceRole.OWNER),
    ("bob@taskflow.dev", "Bob Martinez", "Staff Engineer", WorkspaceRole.ADMIN),
    ("carol@taskflow.dev", "Carol Singh", "Frontend Developer", WorkspaceRole.MEMBER),
    ("dave@taskflow.dev", "Dave Okafor", "QA Engineer", WorkspaceRole.MEMBER),
]
COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b"]

PROJECTS = {
    "Website Redesign": [
        ("Audit current site analytics", "backlog", "low"),
        ("Define new information architecture", "todo", "high"),
        ("Design system tokens", "in_progress", "high"),
        ("Homepage hero section", "in_progress", "medium"),
        ("Accessibility review", "in_review", "high"),
        ("Pricing page copy", "in_review", "medium"),
        ("Set up Lighthouse CI", "done", "medium"),
        ("Migrate blog to new CMS", "backlog", "low"),
        ("Cross-browser testing", "todo", "medium"),
        ("Launch checklist", "todo", "critical"),
        ("Remove legacy jQuery", "done", "low"),
        ("Image optimisation pipeline", "backlog", "medium"),
    ],
    "Mobile App v2": [
        ("Offline mode for task list", "in_progress", "critical"),
        ("Push notification service", "todo", "high"),
        ("Biometric login", "backlog", "medium"),
        ("Crash analytics integration", "done", "high"),
        ("Dark mode support", "in_review", "low"),
        ("Fix keyboard overlap on iOS", "in_progress", "high"),
        ("App store screenshots", "backlog", "low"),
        ("Deep link handling", "todo", "medium"),
        ("Performance profiling", "done", "medium"),
        ("Localisation: Hindi & Spanish", "backlog", "medium"),
        ("Release v2.0 beta", "todo", "critical"),
    ],
    "Platform Reliability": [
        ("Define SLOs for core APIs", "done", "high"),
        ("Add structured logging", "done", "medium"),
        ("Database failover drill", "todo", "critical"),
        ("Alerting runbooks", "in_progress", "high"),
        ("Load test checkout flow", "in_review", "high"),
        ("Rotate service credentials", "todo", "critical"),
        ("Reduce p99 latency on search", "in_progress", "high"),
        ("Backup restore verification", "backlog", "medium"),
        ("Autoscaling policy review", "backlog", "low"),
        ("Postmortem template", "done", "low"),
    ],
}
LABELS = [("bug", "#ef4444"), ("feature", "#6366f1"), ("design", "#ec4899"), ("infra", "#0ea5e9"), ("docs", "#64748b")]
COMMENTS = [
    "Picked this up. First pass is on a branch; will open a PR today.",
    "Blocked on API review - @bob can you take a look?",
    "Looks good to me, minor nit on naming.",
    "Updated the estimate after talking with design.",
    "Let's make sure this is covered by the e2e suite before we ship.",
]


def main() -> None:
    s = get_settings()
    if s.is_production:
        sys.exit("Refusing to seed a production database.")
    rnd = random.Random(42)
    db = get_sessionmaker()()
    try:
        users_repo = UserRepository(db)
        if users_repo.get_by_email(USERS[0][0]):
            print("Demo data already present - nothing to do.")
            return

        users = []
        for (email, name, title, _), color in zip(USERS, COLORS):
            u = users_repo.create(email=email, full_name=name, hashed_password=hash_password(DEMO_PASSWORD), color=color)
            u.job_title = title
            users.append(u)
        alice = users[0]

        ws_svc = WorkspaceService(db)
        ws = ws_svc.create(alice, WorkspaceCreate(name="Acme Engineering", description="Product engineering at Acme"))
        wrepo = WorkspaceRepository(db)
        for u, (_, _, _, role) in zip(users[1:], USERS[1:]):
            wrepo.add_member(ws.id, u.id, role)
        db.flush()

        def ctx_for(user) -> WorkspaceCtx:
            return WorkspaceCtx(db=db, user=user, workspace=ws, membership=wrepo.get_membership(ws.id, user.id))

        actx = ctx_for(alice)
        labels = [ws_svc.create_label(actx, LabelCreate(name=n, color=c)) for n, c in LABELS]
        statuses = {s_.value: s_ for s_ in TaskStatus}
        today = date.today()

        for p_idx, (pname, tasks) in enumerate(PROJECTS.items()):
            psvc = ProjectService(db)
            pout = psvc.create(
                actx,
                ProjectCreate(
                    name=pname, status=ProjectStatus.ACTIVE,
                    priority=[Priority.HIGH, Priority.CRITICAL, Priority.MEDIUM][p_idx],
                    deadline=today + timedelta(days=30 + 20 * p_idx),
                    description=f"Demo project: {pname}",
                    member_ids=[u.id for u in users],
                ),
            )
            project = psvc.repo.get(pout.id, ws.id)
            pctx = ProjectCtx(ws=actx, project=project)
            tsvc = TaskService(db)
            created = []
            for title, status, priority in tasks:
                assignee = rnd.choice(users)
                due = today + timedelta(days=rnd.randint(-5, 25)) if rnd.random() < 0.8 else None
                out = tsvc.create(
                    pctx,
                    TaskCreate(
                        title=title, status=TaskStatus.TODO, priority=Priority(priority),
                        description=f"## Context\n\nWork item for **{pname}**.\n\n- Define scope\n- Implement\n- Verify",
                        assignee_id=assignee.id, due_date=due,
                        label_ids=[l.id for l in rnd.sample(labels, k=rnd.randint(0, 2))],
                    ),
                )
                task = tsvc.repo.get(out.id)
                created.append((task, statuses[status], assignee))

            # Add dependencies/subtasks/comments before moving to final columns.
            for task, final_status, assignee in created:
                tctx = TaskCtx(project=ProjectCtx(ws=ctx_for(assignee), project=project), task=task)
                for st in rnd.sample(["Write tests", "Update docs", "Get review", "Deploy to staging"], k=rnd.randint(0, 3)):
                    tsvc.add_subtask(tctx, SubtaskCreate(title=st))
                if rnd.random() < 0.5:
                    CollabService(db).add_comment(tctx, CommentCreate(body=rnd.choice(COMMENTS)))
            if len(created) > 3:
                # Make one task depend on another unfinished task.
                blocked, blocker = created[-1][0], created[0][0]
                if created[0][1] != TaskStatus.DONE:
                    tsvc.add_dependency(
                        TaskCtx(project=pctx, task=blocked), blocker.id
                    )
            for task, final_status, assignee in created:
                if final_status != TaskStatus.TODO:
                    try:
                        tsvc.move(TaskCtx(project=pctx, task=task), TaskMove(status=final_status))
                    except Exception:  # blocked tasks simply stay in To Do
                        pass

        db.commit()
        print("Seeded demo data. Sign in with any of:")
        for email, name, _, role in USERS:
            print(f"  {email:<22} {DEMO_PASSWORD}   ({role.value})")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()

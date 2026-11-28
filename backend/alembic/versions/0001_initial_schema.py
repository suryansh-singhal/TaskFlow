"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-11-14
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _id():
    return sa.Column("id", sa.Uuid(), nullable=False)


def _ts():
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _fk(name, target, nullable=False, ondelete="CASCADE"):
    return sa.Column(name, sa.Uuid(), sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "users",
        _id(),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(120), nullable=False),
        sa.Column("hashed_password", sa.String(255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("avatar_color", sa.String(9), nullable=False),
        sa.Column("job_title", sa.String(120)),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "refresh_tokens",
        _id(),
        _fk("user_id", "users.id"),
        sa.Column("family_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])

    op.create_table(
        "password_reset_tokens",
        _id(),
        _fk("user_id", "users.id"),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])

    op.create_table(
        "workspaces",
        _id(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(140), nullable=False),
        sa.Column("description", sa.Text()),
        _fk("owner_id", "users.id", ondelete="RESTRICT"),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workspaces_slug", "workspaces", ["slug"], unique=True)
    op.create_index("ix_workspaces_owner_id", "workspaces", ["owner_id"])

    op.create_table(
        "workspace_members",
        _id(),
        _fk("workspace_id", "workspaces.id"),
        _fk("user_id", "users.id"),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_members_workspace_user"),
    )
    op.create_index("ix_workspace_members_user_id", "workspace_members", ["user_id"])

    op.create_table(
        "invitations",
        _id(),
        _fk("workspace_id", "workspaces.id"),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        _fk("invited_by", "users.id"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_invitations_workspace_id", "invitations", ["workspace_id"])
    op.create_index("ix_invitations_email", "invitations", ["email"])

    op.create_table(
        "projects",
        _id(),
        _fk("workspace_id", "workspaces.id"),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("key", sa.String(8), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False),
        sa.Column("deadline", sa.Date()),
        _fk("created_by", "users.id", ondelete="RESTRICT"),
        sa.Column("task_counter", sa.Integer(), nullable=False),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "key", name="uq_projects_workspace_key"),
    )
    op.create_index("ix_projects_workspace_status", "projects", ["workspace_id", "status"])

    op.create_table(
        "project_members",
        _id(),
        _fk("project_id", "projects.id"),
        _fk("user_id", "users.id"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "user_id", name="uq_project_members_project_user"),
    )
    op.create_index("ix_project_members_user_id", "project_members", ["user_id"])

    op.create_table(
        "labels",
        _id(),
        _fk("workspace_id", "workspaces.id"),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("color", sa.String(9), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "name", name="uq_labels_workspace_name"),
    )

    op.create_table(
        "tasks",
        _id(),
        _fk("workspace_id", "workspaces.id"),
        _fk("project_id", "projects.id"),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("priority", sa.String(20), nullable=False),
        sa.Column("due_date", sa.Date()),
        _fk("assignee_id", "users.id", nullable=True, ondelete="SET NULL"),
        _fk("reporter_id", "users.id", ondelete="RESTRICT"),
        sa.Column("position", sa.Float(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "number", name="uq_tasks_project_number"),
    )
    op.create_index(
        "ix_tasks_project_status_position", "tasks", ["project_id", "status", "position"]
    )
    op.create_index("ix_tasks_workspace_assignee", "tasks", ["workspace_id", "assignee_id"])
    op.create_index("ix_tasks_workspace_due_date", "tasks", ["workspace_id", "due_date"])
    op.create_index("ix_tasks_workspace_status", "tasks", ["workspace_id", "status"])

    op.create_table(
        "task_labels",
        _fk("task_id", "tasks.id"),
        _fk("label_id", "labels.id"),
        sa.PrimaryKeyConstraint("task_id", "label_id"),
    )

    op.create_table(
        "task_dependencies",
        _fk("task_id", "tasks.id"),
        _fk("depends_on_id", "tasks.id"),
        sa.PrimaryKeyConstraint("task_id", "depends_on_id"),
        sa.CheckConstraint("task_id <> depends_on_id", name="ck_task_dependencies_no_self_dependency"),
    )
    op.create_index("ix_task_dependencies_depends_on_id", "task_dependencies", ["depends_on_id"])

    op.create_table(
        "subtasks",
        _id(),
        _fk("task_id", "tasks.id"),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("is_done", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Float(), nullable=False),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_subtasks_task_id", "subtasks", ["task_id"])

    op.create_table(
        "comments",
        _id(),
        _fk("task_id", "tasks.id"),
        _fk("author_id", "users.id"),
        _fk("parent_id", "comments.id", nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        *_ts(),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_comments_task_created", "comments", ["task_id", "created_at"])

    op.create_table(
        "attachments",
        _id(),
        _fk("task_id", "tasks.id"),
        _fk("uploaded_by", "users.id"),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("stored_name", sa.String(80), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("stored_name"),
    )
    op.create_index("ix_attachments_task_id", "attachments", ["task_id"])

    op.create_table(
        "notifications",
        _id(),
        _fk("user_id", "users.id"),
        _fk("workspace_id", "workspaces.id", nullable=True),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text()),
        _fk("task_id", "tasks.id", nullable=True),
        _fk("project_id", "projects.id", nullable=True),
        sa.Column("is_read", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notifications_user_read_created", "notifications", ["user_id", "is_read", "created_at"]
    )

    op.create_table(
        "activity_logs",
        _id(),
        _fk("workspace_id", "workspaces.id"),
        _fk("project_id", "projects.id", nullable=True),
        _fk("task_id", "tasks.id", nullable=True),
        _fk("actor_id", "users.id", nullable=True, ondelete="SET NULL"),
        sa.Column("action", sa.String(60), nullable=False),
        sa.Column("summary", sa.String(400), nullable=False),
        sa.Column("meta", sa.JSON()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_activity_workspace_created", "activity_logs", ["workspace_id", "created_at"])
    op.create_index("ix_activity_project_created", "activity_logs", ["project_id", "created_at"])
    op.create_index("ix_activity_task_created", "activity_logs", ["task_id", "created_at"])


def downgrade() -> None:
    for table in [
        "activity_logs",
        "notifications",
        "attachments",
        "comments",
        "subtasks",
        "task_dependencies",
        "task_labels",
        "tasks",
        "labels",
        "project_members",
        "projects",
        "invitations",
        "workspace_members",
        "workspaces",
        "password_reset_tokens",
        "refresh_tokens",
        "users",
    ]:
        op.drop_table(table)

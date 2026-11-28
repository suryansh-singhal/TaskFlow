import re
import uuid
from datetime import timedelta

from sqlalchemy.orm import Session

from app.api.deps import WorkspaceCtx
from app.core import security
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationFailure
from app.db.base import as_utc, utcnow
from app.models import Invitation, NotificationType, User, Workspace, WorkspaceMember, WorkspaceRole
from app.repositories.user_repo import UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.workspace import (
    InviteCreate,
    LabelCreate,
    WorkspaceCreate,
    WorkspaceUpdate,
)
from app.services.common import notify, record_activity
from app.tasks.dispatch import enqueue_email


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:100] or "workspace"


class WorkspaceService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = WorkspaceRepository(db)
        self.settings = get_settings()

    # --- workspaces -----------------------------------------------------
    def create(self, user: User, data: WorkspaceCreate) -> Workspace:
        base = slugify(data.name)
        slug, n = base, 1
        while self.repo.slug_exists(slug):
            n += 1
            slug = f"{base}-{n}"
        ws = self.repo.create(
            name=data.name.strip(), slug=slug, description=data.description, owner_id=user.id
        )
        record_activity(
            self.db, workspace_id=ws.id, actor_id=user.id, action="workspace.created",
            summary=f"{user.full_name} created the workspace {ws.name}",
        )
        return ws

    def update(self, ctx: WorkspaceCtx, data: WorkspaceUpdate) -> Workspace:
        ctx.require_admin()
        for field, value in data.model_dump(exclude_unset=True).items():
            if field == "name" and value is None:
                continue
            setattr(ctx.workspace, field, value)
        self.db.flush()
        return ctx.workspace

    def delete(self, ctx: WorkspaceCtx) -> None:
        ctx.require_owner()
        self.repo.delete(ctx.workspace)

    # --- members --------------------------------------------------------
    def change_role(self, ctx: WorkspaceCtx, member_id: uuid.UUID, role: WorkspaceRole) -> WorkspaceMember:
        ctx.require_owner()  # only the owner can promote/demote admins
        member = self._member(ctx, member_id)
        if member.role == WorkspaceRole.OWNER:
            raise ForbiddenError("The owner's role cannot be changed")
        if role == WorkspaceRole.OWNER:
            raise ValidationFailure("Ownership transfer is not supported")
        member.role = role
        self.db.flush()
        record_activity(
            self.db, workspace_id=ctx.workspace.id, actor_id=ctx.user.id, action="member.role_changed",
            summary=f"{ctx.user.full_name} changed {member.user.full_name}'s role to {role.value}",
        )
        return member

    def remove_member(self, ctx: WorkspaceCtx, member_id: uuid.UUID) -> None:
        member = self._member(ctx, member_id)
        is_self = member.user_id == ctx.user.id
        if member.role == WorkspaceRole.OWNER:
            raise ForbiddenError("The workspace owner cannot be removed")
        if not is_self:
            ctx.require_admin()
            if member.role == WorkspaceRole.ADMIN and not ctx.is_owner:
                raise ForbiddenError("Only the owner can remove admins")
        name = member.user.full_name
        self.repo.remove_member(member)
        record_activity(
            self.db, workspace_id=ctx.workspace.id, actor_id=ctx.user.id,
            action="member.left" if is_self else "member.removed",
            summary=f"{name} left the workspace" if is_self else f"{ctx.user.full_name} removed {name}",
        )

    def _member(self, ctx: WorkspaceCtx, member_id: uuid.UUID) -> WorkspaceMember:
        member = self.repo.get_member_by_id(ctx.workspace.id, member_id)
        if member is None:
            raise NotFoundError("Member not found")
        return member

    # --- invitations ----------------------------------------------------
    def invite(self, ctx: WorkspaceCtx, data: InviteCreate) -> tuple[Invitation, str]:
        ctx.require_admin()
        if data.role == WorkspaceRole.OWNER:
            raise ValidationFailure("Cannot invite someone as owner")
        if data.role == WorkspaceRole.ADMIN and not ctx.is_owner:
            raise ForbiddenError("Only the owner can invite admins")
        email = data.email.lower()
        existing_user = UserRepository(self.db).get_by_email(email)
        if existing_user and self.repo.get_membership(ctx.workspace.id, existing_user.id):
            raise ConflictError("This person is already a member")
        if self.repo.pending_invitation(ctx.workspace.id, email):
            raise ConflictError("An invitation for this email is already pending")

        token = security.generate_opaque_token()
        inv = self.repo.create_invitation(
            workspace_id=ctx.workspace.id,
            email=email,
            role=data.role,
            token_hash=security.hash_token(token),
            invited_by=ctx.user.id,
            expires_at=utcnow() + timedelta(days=self.settings.invitation_expire_days),
        )
        link = f"{self.settings.frontend_url}/invite/{token}"
        enqueue_email(
            self.db, email, f"You're invited to {ctx.workspace.name} on TaskFlow",
            f"{ctx.user.full_name} invited you to join {ctx.workspace.name} as {data.role.value}.\n\n"
            f"Accept the invitation: {link}\n\nThis link expires in {self.settings.invitation_expire_days} days.",
        )
        if existing_user:
            notify(
                self.db, recipient_id=existing_user.id, actor_id=ctx.user.id,
                type=NotificationType.INVITATION, title=f"Invitation to {ctx.workspace.name}",
                body=f"{ctx.user.full_name} invited you as {data.role.value}",
                workspace_id=None,
            )
        record_activity(
            self.db, workspace_id=ctx.workspace.id, actor_id=ctx.user.id, action="member.invited",
            summary=f"{ctx.user.full_name} invited {email}",
        )
        return inv, link

    def accept_invitation(self, user: User, token: str) -> Workspace:
        inv = self.repo.get_invitation_by_hash(security.hash_token(token))
        if inv is None:
            raise NotFoundError("Invitation not found")
        if inv.accepted_at is not None:
            raise ConflictError("This invitation was already used")
        if as_utc(inv.expires_at) < utcnow():
            raise ValidationFailure("This invitation has expired")
        if inv.email.lower() != user.email.lower():
            raise ForbiddenError("This invitation was sent to a different email address")
        ws = self.repo.get(inv.workspace_id)
        if ws is None:
            raise NotFoundError("Workspace no longer exists")
        if not self.repo.get_membership(ws.id, user.id):
            self.repo.add_member(ws.id, user.id, inv.role)
            record_activity(
                self.db, workspace_id=ws.id, actor_id=user.id, action="member.joined",
                summary=f"{user.full_name} joined the workspace",
            )
        inv.accepted_at = utcnow()
        return ws

    def revoke_invitation(self, ctx: WorkspaceCtx, invitation_id: uuid.UUID) -> None:
        ctx.require_admin()
        inv = self.repo.get_invitation(ctx.workspace.id, invitation_id)
        if inv is None:
            raise NotFoundError("Invitation not found")
        self.db.delete(inv)
        self.db.flush()

    # --- labels ---------------------------------------------------------
    def create_label(self, ctx: WorkspaceCtx, data: LabelCreate):
        if self.repo.get_label_by_name(ctx.workspace.id, data.name):
            raise ConflictError("A label with this name already exists")
        return self.repo.create_label(ctx.workspace.id, data.name.strip(), data.color)

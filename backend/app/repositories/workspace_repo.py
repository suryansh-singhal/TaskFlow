import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models import Invitation, Label, Workspace, WorkspaceMember, WorkspaceRole


class WorkspaceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, workspace_id: uuid.UUID) -> Workspace | None:
        return self.db.get(Workspace, workspace_id)

    def slug_exists(self, slug: str) -> bool:
        return self.db.scalar(select(func.count()).select_from(Workspace).where(Workspace.slug == slug)) > 0

    def create(self, *, name: str, slug: str, description: str | None, owner_id: uuid.UUID) -> Workspace:
        ws = Workspace(name=name, slug=slug, description=description, owner_id=owner_id)
        self.db.add(ws)
        self.db.flush()
        self.add_member(ws.id, owner_id, WorkspaceRole.OWNER)
        return ws

    def delete(self, ws: Workspace) -> None:
        self.db.delete(ws)
        self.db.flush()

    def list_for_user(self, user_id: uuid.UUID) -> list[tuple[Workspace, WorkspaceRole]]:
        rows = self.db.execute(
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == user_id)
            .order_by(Workspace.name)
        ).all()
        return [(w, r) for w, r in rows]

    # --- members --------------------------------------------------------
    def get_membership(self, workspace_id: uuid.UUID, user_id: uuid.UUID) -> WorkspaceMember | None:
        return self.db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id
            )
        )

    def add_member(self, workspace_id: uuid.UUID, user_id: uuid.UUID, role: WorkspaceRole) -> WorkspaceMember:
        m = WorkspaceMember(workspace_id=workspace_id, user_id=user_id, role=role, joined_at=utcnow())
        self.db.add(m)
        self.db.flush()
        return m

    def list_members(self, workspace_id: uuid.UUID) -> list[WorkspaceMember]:
        return list(
            self.db.scalars(
                select(WorkspaceMember)
                .where(WorkspaceMember.workspace_id == workspace_id)
                .order_by(WorkspaceMember.joined_at)
            ).unique()
        )

    def get_member_by_id(self, workspace_id: uuid.UUID, member_id: uuid.UUID) -> WorkspaceMember | None:
        return self.db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.id == member_id
            )
        )

    def remove_member(self, member: WorkspaceMember) -> None:
        self.db.delete(member)
        self.db.flush()

    # --- invitations ----------------------------------------------------
    def create_invitation(self, **kw) -> Invitation:
        inv = Invitation(created_at=utcnow(), **kw)
        self.db.add(inv)
        self.db.flush()
        return inv

    def get_invitation_by_hash(self, token_hash: str) -> Invitation | None:
        return self.db.scalar(select(Invitation).where(Invitation.token_hash == token_hash))

    def pending_invitation(self, workspace_id: uuid.UUID, email: str) -> Invitation | None:
        return self.db.scalar(
            select(Invitation).where(
                Invitation.workspace_id == workspace_id,
                Invitation.email == email.lower(),
                Invitation.accepted_at.is_(None),
                Invitation.expires_at > utcnow(),
            )
        )

    def list_invitations(self, workspace_id: uuid.UUID) -> list[Invitation]:
        return list(
            self.db.scalars(
                select(Invitation)
                .where(Invitation.workspace_id == workspace_id, Invitation.accepted_at.is_(None))
                .order_by(Invitation.created_at.desc())
            )
        )

    def get_invitation(self, workspace_id: uuid.UUID, invitation_id: uuid.UUID) -> Invitation | None:
        return self.db.scalar(
            select(Invitation).where(
                Invitation.workspace_id == workspace_id, Invitation.id == invitation_id
            )
        )

    # --- labels ---------------------------------------------------------
    def list_labels(self, workspace_id: uuid.UUID) -> list[Label]:
        return list(
            self.db.scalars(select(Label).where(Label.workspace_id == workspace_id).order_by(Label.name))
        )

    def get_label_by_name(self, workspace_id: uuid.UUID, name: str) -> Label | None:
        return self.db.scalar(
            select(Label).where(Label.workspace_id == workspace_id, func.lower(Label.name) == name.lower())
        )

    def create_label(self, workspace_id: uuid.UUID, name: str, color: str) -> Label:
        label = Label(workspace_id=workspace_id, name=name, color=color)
        self.db.add(label)
        self.db.flush()
        return label

    def labels_by_ids(self, workspace_id: uuid.UUID, ids: list[uuid.UUID]) -> list[Label]:
        if not ids:
            return []
        return list(
            self.db.scalars(
                select(Label).where(Label.workspace_id == workspace_id, Label.id.in_(ids))
            )
        )

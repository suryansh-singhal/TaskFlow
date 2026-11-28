import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.base import utcnow
from app.models import PasswordResetToken, RefreshToken, User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(User.email == email.lower()))

    def create(self, *, email: str, full_name: str, hashed_password: str, color: str) -> User:
        user = User(
            email=email.lower(), full_name=full_name, hashed_password=hashed_password,
            avatar_color=color,
        )
        self.db.add(user)
        self.db.flush()
        return user

    # --- refresh tokens -------------------------------------------------
    def add_refresh_token(
        self, *, jti: uuid.UUID, user_id: uuid.UUID, family_id: uuid.UUID,
        token_hash: str, expires_at: datetime,
    ) -> RefreshToken:
        row = RefreshToken(
            id=jti, user_id=user_id, family_id=family_id, token_hash=token_hash,
            expires_at=expires_at, created_at=utcnow(),
        )
        self.db.add(row)
        self.db.flush()
        return row

    def get_refresh_token(self, jti: uuid.UUID) -> RefreshToken | None:
        return self.db.get(RefreshToken, jti)

    def revoke_family(self, family_id: uuid.UUID) -> None:
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )

    def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )

    # --- password reset -------------------------------------------------
    def add_reset_token(self, user_id: uuid.UUID, token_hash: str, expires_at: datetime) -> None:
        self.db.add(
            PasswordResetToken(
                user_id=user_id, token_hash=token_hash, expires_at=expires_at,
                created_at=utcnow(),
            )
        )
        self.db.flush()

    def get_reset_token(self, token_hash: str) -> PasswordResetToken | None:
        return self.db.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )

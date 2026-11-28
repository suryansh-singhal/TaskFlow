import random
import uuid
from datetime import timedelta

import jwt
from sqlalchemy.orm import Session

from app.core import security
from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    UnauthorizedError,
    ValidationFailure,
)
from app.db.base import as_utc, utcnow
from app.models import User
from app.repositories.user_repo import UserRepository
from app.schemas.auth import RegisterRequest, TokenPair, UserUpdate
from app.tasks.dispatch import enqueue_email

AVATAR_COLORS = ["#6366f1", "#0ea5e9", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#ec4899", "#14b8a6"]

# Verified against when the email is unknown, so response time does not reveal
# whether an account exists.
_DUMMY_HASH = security.hash_password("not-a-real-password-1")


class AuthService:
    def __init__(self, db: Session):
        self.db = db
        self.users = UserRepository(db)
        self.settings = get_settings()

    # --- registration / login ------------------------------------------
    def register(self, data: RegisterRequest) -> User:
        if self.users.get_by_email(data.email):
            raise ConflictError("An account with this email already exists")
        return self.users.create(
            email=data.email,
            full_name=data.full_name,
            hashed_password=security.hash_password(data.password),
            color=random.choice(AVATAR_COLORS),
        )

    def login(self, email: str, password: str) -> tuple[User, TokenPair]:
        user = self.users.get_by_email(email)
        ok = security.verify_password(password, user.hashed_password if user else _DUMMY_HASH)
        if not user or not ok or not user.is_active:
            raise UnauthorizedError("Invalid email or password")
        return user, self._issue(user.id, uuid.uuid4())

    # --- tokens ---------------------------------------------------------
    def _issue(self, user_id: uuid.UUID, family_id: uuid.UUID) -> TokenPair:
        jti = uuid.uuid4()
        refresh = security.create_refresh_token(user_id, family_id, jti)
        self.users.add_refresh_token(
            jti=jti,
            user_id=user_id,
            family_id=family_id,
            token_hash=security.hash_token(refresh),
            expires_at=utcnow() + timedelta(days=self.settings.refresh_token_expire_days),
        )
        return TokenPair(access_token=security.create_access_token(user_id), refresh_token=refresh)

    def refresh(self, refresh_token: str) -> TokenPair:
        """Rotation with reuse detection: each refresh token works exactly once.
        Presenting an already-used token means it may have been stolen, so the
        entire token family is revoked."""
        try:
            payload = security.decode_token(refresh_token, "refresh")
            jti = uuid.UUID(payload["jti"])
        except (jwt.PyJWTError, ValueError):
            raise UnauthorizedError("Invalid refresh token")

        row = self.users.get_refresh_token(jti)
        if row is None or row.token_hash != security.hash_token(refresh_token):
            raise UnauthorizedError("Invalid refresh token")
        if row.revoked_at is not None:
            self.users.revoke_family(row.family_id)
            self.db.commit()  # persist the revocation even though we raise below
            raise UnauthorizedError("Refresh token reuse detected; please sign in again")
        if as_utc(row.expires_at) < utcnow():
            raise UnauthorizedError("Refresh token expired")

        user = self.users.get(row.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Invalid refresh token")

        row.revoked_at = utcnow()
        return self._issue(user.id, row.family_id)

    def logout(self, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        try:
            payload = security.decode_token(refresh_token, "refresh")
            self.users.revoke_family(uuid.UUID(payload["fam"]))
        except (jwt.PyJWTError, ValueError, KeyError):
            return  # logging out with a bad token is a no-op, not an error

    # --- profile --------------------------------------------------------
    def update_profile(self, user: User, data: UserUpdate) -> User:
        for field, value in data.model_dump(exclude_unset=True).items():
            if field == "full_name" and value is not None:
                value = value.strip()
                if not value:
                    raise ValidationFailure("Name cannot be blank")
            setattr(user, field, value)
        self.db.flush()
        return user

    def change_password(self, user: User, current: str, new: str) -> None:
        if not security.verify_password(current, user.hashed_password):
            raise ValidationFailure("Current password is incorrect")
        user.hashed_password = security.hash_password(new)
        self.users.revoke_all_for_user(user.id)

    # --- password reset -------------------------------------------------
    def forgot_password(self, email: str) -> None:
        """Always succeeds from the caller's point of view (no account enumeration)."""
        user = self.users.get_by_email(email)
        if not user or not user.is_active:
            return
        token = security.generate_opaque_token()
        self.users.add_reset_token(
            user.id,
            security.hash_token(token),
            utcnow() + timedelta(minutes=self.settings.reset_token_expire_minutes),
        )
        link = f"{self.settings.frontend_url}/reset-password?token={token}"
        enqueue_email(
            self.db,
            user.email,
            "Reset your TaskFlow password",
            f"Hi {user.full_name},\n\nUse this link to reset your password "
            f"(valid for {self.settings.reset_token_expire_minutes} minutes):\n{link}\n\n"
            "If you did not request this, ignore this email.",
        )

    def reset_password(self, token: str, new_password: str) -> None:
        row = self.users.get_reset_token(security.hash_token(token))
        if row is None or row.used_at is not None:
            raise ValidationFailure("Reset link is invalid or has already been used")
        if as_utc(row.expires_at) < utcnow():
            raise ValidationFailure("Reset link has expired")
        user = self.users.get(row.user_id)
        if user is None:
            raise NotFoundError("User not found")
        user.hashed_password = security.hash_password(new_password)
        row.used_at = utcnow()
        self.users.revoke_all_for_user(user.id)  # sign out everywhere

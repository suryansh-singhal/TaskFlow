import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()
ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_token(token: str) -> str:
    """Refresh/reset/invite tokens are stored only as SHA-256 digests."""
    return hashlib.sha256(token.encode()).hexdigest()


def generate_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def _now() -> datetime:
    return datetime.now(UTC)


def create_access_token(user_id: uuid.UUID) -> str:
    s = get_settings()
    now = _now()
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_expire_minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, s.secret_key, algorithm=ALGORITHM)


def create_refresh_token(user_id: uuid.UUID, family_id: uuid.UUID, jti: uuid.UUID) -> str:
    s = get_settings()
    now = _now()
    payload = {
        "sub": str(user_id),
        "type": "refresh",
        "fam": str(family_id),
        "iat": now,
        "exp": now + timedelta(days=s.refresh_token_expire_days),
        "jti": str(jti),
    }
    return jwt.encode(payload, s.secret_key, algorithm=ALGORITHM)


def decode_token(token: str, expected_type: str) -> dict:
    """Raises jwt.PyJWTError on any problem (expiry, signature, wrong type)."""
    s = get_settings()
    payload = jwt.decode(
        token,
        s.secret_key,
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub", "type", "jti"]},
    )
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("wrong token type")
    return payload

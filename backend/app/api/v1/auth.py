import time

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context, get_current_user
from app.core.denylist import revoke_jti
from app.core.rate_limit import rate_limit
from app.db.session import get_db
from app.models import User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenPair,
    UserOut,
    UserUpdate,
)
from app.schemas.common import Message
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register", response_model=TokenPair, status_code=201,
    dependencies=[Depends(rate_limit("register", "rate_limit_register"))],
)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    svc = AuthService(db)
    user = svc.register(data)
    _, tokens = svc.login(user.email, data.password)
    return tokens


@router.post(
    "/login", response_model=TokenPair,
    dependencies=[Depends(rate_limit("login", "rate_limit_login"))],
)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    _, tokens = AuthService(db).login(data.email, data.password)
    return tokens


@router.post("/refresh", response_model=TokenPair, dependencies=[Depends(rate_limit("refresh", "rate_limit_login"))])
def refresh(data: RefreshRequest, db: Session = Depends(get_db)):
    return AuthService(db).refresh(data.refresh_token)


@router.post("/logout", response_model=Message)
def logout(
    data: LogoutRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    """Revokes the refresh-token family and denylists the presented access token."""
    AuthService(db).logout(data.refresh_token)
    revoke_jti(auth.token_jti, auth.token_exp - int(time.time()))
    return Message(message="Logged out")


@router.post(
    "/forgot-password", response_model=Message,
    dependencies=[Depends(rate_limit("forgot", "rate_limit_password_reset"))],
)
def forgot_password(data: ForgotPasswordRequest, db: Session = Depends(get_db)):
    AuthService(db).forgot_password(data.email)
    return Message(message="If an account exists for that email, a reset link has been sent")


@router.post(
    "/reset-password", response_model=Message,
    dependencies=[Depends(rate_limit("reset", "rate_limit_password_reset"))],
)
def reset_password(data: ResetPasswordRequest, db: Session = Depends(get_db)):
    AuthService(db).reset_password(data.token, data.new_password)
    return Message(message="Password updated")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(data: UserUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return AuthService(db).update_profile(user, data)


@router.post("/change-password", response_model=Message)
def change_password(
    data: ChangePasswordRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    AuthService(db).change_password(user, data.current_password, data.new_password)
    return Message(message="Password changed; please sign in again on other devices")

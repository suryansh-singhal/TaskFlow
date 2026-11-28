from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "TaskFlow"
    environment: str = "development"  # development | production | test
    debug: bool = False

    database_url: str = "postgresql+psycopg://taskflow:taskflow@localhost:5432/taskflow"
    redis_url: str = "redis://localhost:6379/0"

    # No default in production: validated below.
    secret_key: str = "dev-only-insecure-change-me-dev-only-insecure"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    reset_token_expire_minutes: int = 30
    invitation_expire_days: int = 7

    cors_origins: list[str] = ["http://localhost:5173", "http://localhost:8080"]
    frontend_url: str = "http://localhost:8080"

    upload_dir: str = "/tmp/taskflow-uploads"
    max_upload_bytes: int = 5 * 1024 * 1024
    allowed_upload_types: list[str] = [
        "image/png",
        "image/jpeg",
        "image/gif",
        "application/pdf",
        "text/plain",
    ]

    # Rate limits: "<count>/<window seconds>"
    rate_limit_enabled: bool = True
    rate_limit_login: str = "10/60"
    rate_limit_register: str = "10/60"
    rate_limit_password_reset: str = "5/60"

    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"
    celery_task_always_eager: bool = False

    # Dev email: emails are logged and written to this folder instead of sent.
    email_outbox_dir: str = "/tmp/taskflow-outbox"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v):
        if isinstance(v, str):
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def validate_for_runtime(self) -> None:
        if self.is_production and (
            self.secret_key.startswith("dev-only") or len(self.secret_key) < 32
        ):
            raise RuntimeError("SECRET_KEY must be set to a strong value (>=32 chars) in production")


@lru_cache
def get_settings() -> Settings:
    return Settings()

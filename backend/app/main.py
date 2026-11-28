import asyncio
import time
import uuid
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

import app.db.hooks  # noqa: F401  (registers after-commit hooks)
from app.api.v1 import dev
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.redis import get_redis
from app.ws.manager import redis_listener, set_event_loop

log = get_logger("taskflow")


@asynccontextmanager
async def lifespan(_: FastAPI):
    s = get_settings()
    s.validate_for_runtime()
    set_event_loop(asyncio.get_running_loop())
    listener = None
    if get_redis() is not None:
        listener = asyncio.create_task(redis_listener())
    log.info("startup", environment=s.environment, redis=get_redis() is not None)
    yield
    if listener:
        listener.cancel()
    set_event_loop(None)


def create_app() -> FastAPI:
    s = get_settings()
    configure_logging(s.debug)
    app = FastAPI(
        title="TaskFlow API",
        version="1.0.0",
        description="Collaborative project management & workflow platform.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        log.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            ms=round((time.perf_counter() - start) * 1000, 1),
        )
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix="/api/v1")
    if s.environment == "development":
        app.include_router(dev.router, prefix="/api/v1")

    @app.get("/api/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    return app


app = create_app()

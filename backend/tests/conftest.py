import os
import tempfile
import uuid
from pathlib import Path

# Environment must be configured before the app (and its cached settings) is imported.
_tmp = tempfile.mkdtemp(prefix="taskflow-tests-")
os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("DATABASE_URL", os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_tmp}/test.db"))
os.environ["SECRET_KEY"] = "test-secret-key-that-is-long-enough-for-hs256-0123456789"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["EMAIL_OUTBOX_DIR"] = f"{_tmp}/outbox"
os.environ["RATE_LIMIT_ENABLED"] = "false"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core import denylist, rate_limit  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services import email  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def _migrate():
    """Schema is built by the real Alembic migration, so the tests also prove it works."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def _clean_state():
    yield
    engine = get_engine()
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(text(f'DELETE FROM "{table.name}"'))
    rate_limit.reset_memory_limits()
    denylist._mem.clear()
    email.OUTBOX.clear()


@pytest.fixture
def settings():
    s = get_settings()
    original = s.model_copy()
    yield s
    for field in type(s).model_fields:
        setattr(s, field, getattr(original, field))


@pytest.fixture
def client():
    with TestClient(app) as c:  # context manager runs the lifespan (WebSocket event loop)
        yield c


class Actor:
    def __init__(self, client: TestClient, name: str):
        self.client = client
        self.email = f"{name.lower()}-{uuid.uuid4().hex[:6]}@example.com"
        self.password = "Password123"
        r = client.post(
            "/api/v1/auth/register",
            json={"email": self.email, "full_name": name, "password": self.password},
        )
        assert r.status_code == 201, r.text
        self.tokens = r.json()
        self.id = self.get("/auth/me").json()["id"]
        self.name = name

    @property
    def headers(self) -> dict:
        return {"Authorization": f"Bearer {self.tokens['access_token']}"}

    def request(self, method: str, path: str, **kw):
        return self.client.request(method, f"/api/v1{path}", headers=self.headers, **kw)

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, json=None, **kw):
        return self.request("POST", path, json=json, **kw)

    def patch(self, path, json=None, **kw):
        return self.request("PATCH", path, json=json, **kw)

    def delete(self, path, **kw):
        return self.request("DELETE", path, **kw)


@pytest.fixture
def make_actor(client):
    def _make(name: str = "User") -> Actor:
        return Actor(client, name)

    return _make


@pytest.fixture
def alice(make_actor):
    return make_actor("Alice")


@pytest.fixture
def bob(make_actor):
    return make_actor("Bob")


@pytest.fixture
def mallory(make_actor):
    return make_actor("Mallory")


def create_workspace(actor: Actor, name: str = "Acme") -> dict:
    r = actor.post("/workspaces", {"name": name})
    assert r.status_code == 201, r.text
    return r.json()


def add_member(owner: Actor, ws: dict, member: Actor, role: str = "member") -> None:
    """Invite + accept through the real flow."""
    r = owner.post(f"/workspaces/{ws['id']}/invitations", {"email": member.email, "role": role})
    assert r.status_code == 201, r.text
    token = r.json()["invite_link"].rsplit("/", 1)[1]
    r = member.post("/invitations/accept", {"token": token})
    assert r.status_code == 200, r.text


def create_project(actor: Actor, ws: dict, name: str = "Website", **extra) -> dict:
    r = actor.post(f"/workspaces/{ws['id']}/projects", {"name": name, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def create_task(actor: Actor, ws: dict, project: dict, title: str = "Task", **extra) -> dict:
    r = actor.post(f"/workspaces/{ws['id']}/projects/{project['id']}/tasks", {"title": title, **extra})
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
def helpers():
    class H:
        workspace = staticmethod(create_workspace)
        add_member = staticmethod(add_member)
        project = staticmethod(create_project)
        task = staticmethod(create_task)

    return H

# TaskFlow — Collaborative Project Management & Workflow Platform

A multi-tenant project management platform (think a compact Trello + Jira + Asana) built to demonstrate production-minded backend engineering: layered architecture, resource-level authorization, refresh-token rotation, real-time collaboration over WebSockets, background jobs, and a migration-driven PostgreSQL schema.

> **Status at a glance** — see [Project status & honest limitations](#project-status--honest-limitations) before you demo this. Short version: all code is written and consistent; the backend test-suite and Docker stack have **not yet been executed end-to-end** in the environment that generated them, so run the verification commands in [Testing](#testing) first.

## Contents
1. [Features](#features) · 2. [Tech stack](#tech-stack) · 3. [Architecture](#architecture) · 4. [Database](#database-er-diagram) · 5. [Directory structure](#directory-structure) · 6. [API](#api-reference) · 7. [Install & run](#installation--running) · 8. [Configuration](#environment-configuration) · 9. [Docker](#docker-setup) · 10. [Testing](#testing) · 11. [Demo credentials](#demo-credentials) · 12. [Screenshots](#screenshots) · 13. [Deployment](#deploying-to-a-cloud-vm) · 14. [Status](#project-status--honest-limitations) · 15. [Future work](#future-improvements) · 16. [Resume bullets](#resume-bullets)

## Features

| Area | What's implemented |
|---|---|
| **Auth** | Register/login, Argon2id hashing, JWT access (15 min) + refresh (7 d) tokens, **refresh-token rotation with reuse detection** (a replayed token revokes the whole family), logout that revokes the refresh family **and denylists the access token's `jti`**, profile edit, change password, forgot/reset password (dev "outbox" instead of real SMTP), rate-limited auth endpoints |
| **Workspaces** | Create/edit/delete, roles **Owner / Admin / Member**, invite by email or shareable link (hashed, expiring, single-use tokens), role changes, member removal |
| **Projects** | Key prefix (`WEB-12`), description, status, priority, deadline, member assignment, overview with progress, per-project activity history |
| **Kanban** | Backlog / To Do / In Progress / In Review / Done; drag-and-drop with **fractional indexing** (one `UPDATE` per move, no column renumbering); priorities, due dates, workspace labels, Markdown descriptions, subtasks/checklists, **dependencies** (a blocked task can't move to Done; cycles rejected), comments with `@mentions`, validated file attachments |
| **Real-time** | WebSocket room per project: live board sync, presence avatars, per-user notification channel; Redis pub/sub fans events across API workers |
| **Notifications** | Assignment, mention, comment, deadline (Celery beat hourly job), invitation; unread badge + notification centre |
| **Analytics** | Totals, completed vs pending, overdue, priority distribution, per-project progress, team productivity, 7-day completion trend (Recharts) |
| **Productivity** | Global search, filter/sort/paginate tasks (assignee, status, priority, label, due range, overdue), personal "My tasks" with upcoming deadlines |
| **UI** | Sidebar SaaS layout, light/dark theme, skeletons, empty states, toasts, confirm dialogs, form validation, responsive |

## Tech stack

**Backend** Python 3.12, FastAPI, SQLAlchemy 2.0 (typed `Mapped[]` models), Pydantic v2, PostgreSQL 16, Alembic, Redis 7, Celery 5, PyJWT, argon2-cffi, structlog
**Frontend** React 18, TypeScript, Vite, Tailwind CSS, shadcn/ui-style components (hand-authored on the shadcn conventions: `cva` + `tailwind-merge` + CSS variables), React Router 6, TanStack Query 5, Zustand, Axios, Recharts, dnd-kit
**Infra** Docker + Compose, Nginx, GitHub Actions, pytest, Vitest + Testing Library, Playwright

## Architecture

```mermaid
flowchart LR
  subgraph Browser
    SPA["React SPA<br/>TanStack Query · Zustand"]
  end
  subgraph Edge
    NGINX["Nginx<br/>static files · /api proxy · WS upgrade"]
  end
  subgraph Backend
    API["FastAPI (uvicorn)<br/>routes → services → repositories"]
    WORKER["Celery worker"]
    BEAT["Celery beat"]
  end
  PG[("PostgreSQL")]
  REDIS[("Redis<br/>pub/sub · rate limits · token denylist · broker")]
  FS[["Upload volume"]]

  SPA -- "HTTPS REST /api/v1" --> NGINX
  SPA <-- "WebSocket /api/v1/ws" --> NGINX
  NGINX --> API
  API --> PG
  API --> FS
  API <-- "publish/subscribe events" --> REDIS
  API -- "enqueue (email, notifications)" --> REDIS
  REDIS --> WORKER
  BEAT -- "hourly deadline reminders<br/>daily token purge" --> REDIS
  WORKER --> PG
  WORKER -- "publish notification.new" --> REDIS
```

### Backend layering

```
HTTP request
  └─ api/v1/*.py        thin routers: parse input, declare dependencies, return schemas
       └─ api/deps.py   dependency injection: DB session (1 transaction/request), current user,
                         WorkspaceCtx → ProjectCtx → TaskCtx (each step re-checks membership)
            └─ services/   business rules, permissions, activity log, events, notifications
                 └─ repositories/   all SQL (eager loading, filters, pagination, fractional index)
                      └─ models/     SQLAlchemy 2.0 declarative models
```

Key decisions (good interview talking points):

* **Resource-level authorization by construction.** Every route that touches a workspace resource depends on `workspace_ctx → project_ctx → task_ctx`. A task id from another tenant resolves to **404**, not 403, so ids can't be probed. Covered by `tests/test_isolation.py`.
* **One transaction per request**, committed by the session dependency; side effects (WebSocket publish, Celery enqueue) are registered with `after_commit` hooks so clients are never told about data that later rolls back.
* **Refresh-token rotation with families.** Each refresh issues a new token in the same family; presenting an already-used token revokes the entire family (stolen-token detection). Only SHA-256 hashes are stored.
* **Fractional indexing for ordering.** Moving a card computes a position between its neighbours; the column is renumbered only when float precision is exhausted.
* **Graceful degradation.** Without Redis, rate limiting, the token denylist and event fan-out fall back to in-process implementations, so tests and a bare `uvicorn` run work.
* **N+1 avoidance.** Relationship loading strategies are declared on the models (`lazy="joined"` for to-one user references, `lazy="selectin"` for labels/collections) and subtask/comment/blocked counts are computed with grouped aggregate queries, so board and list endpoints use a constant number of queries.
* **Safe uploads.** MIME allow-list, size cap enforced while reading, random on-disk names, `Content-Disposition: attachment` + `nosniff` on download.

### Real-time protocol

```
client → {"type":"auth","token":"<access JWT>"}        first frame, 5 s deadline (token never in URL)
server → {"type":"auth.ok"}
client → {"type":"subscribe","project_id":"…"}          authorised against workspace membership
server → {"type":"subscribed","presence":[user ids]}
server → {"type":"task.created|task.updated|task.moved|task.deleted|comment.*|presence.update","data":{…},"ts":"…"}
server → {"type":"notification.new","data":{"id":"…"}}  on the user's private channel
```

The client reacts to events by invalidating TanStack Query caches, so REST stays the single source of truth.

## Database (ER diagram)

```mermaid
erDiagram
  users ||--o{ refresh_tokens : has
  users ||--o{ password_reset_tokens : has
  users ||--o{ workspaces : owns
  workspaces ||--o{ workspace_members : has
  users ||--o{ workspace_members : "joins as"
  workspaces ||--o{ invitations : issues
  workspaces ||--o{ projects : contains
  workspaces ||--o{ labels : defines
  projects ||--o{ project_members : has
  users ||--o{ project_members : "assigned to"
  projects ||--o{ tasks : contains
  users ||--o{ tasks : "assigned / reported"
  tasks ||--o{ task_labels : tagged
  labels ||--o{ task_labels : applied
  tasks ||--o{ task_dependencies : "blocked by"
  tasks ||--o{ subtasks : has
  tasks ||--o{ comments : has
  comments ||--o{ comments : "reply to"
  tasks ||--o{ attachments : has
  users ||--o{ notifications : receives
  workspaces ||--o{ activity_logs : records

  users {
    uuid id PK
    string email UK
    string password_hash
    string full_name
    string avatar_color
    bool is_active
  }
  refresh_tokens {
    uuid id PK
    uuid user_id FK
    uuid family_id
    string token_hash UK
    datetime expires_at
    datetime revoked_at
  }
  workspaces {
    uuid id PK
    string name
    string slug UK
    uuid owner_id FK
  }
  workspace_members {
    uuid id PK
    uuid workspace_id FK
    uuid user_id FK
    enum role
  }
  invitations {
    uuid id PK
    uuid workspace_id FK
    string email
    enum role
    string token_hash UK
    datetime expires_at
    datetime accepted_at
  }
  projects {
    uuid id PK
    uuid workspace_id FK
    string name
    string key "UK per workspace"
    enum status
    enum priority
    date deadline
  }
  tasks {
    uuid id PK
    uuid project_id FK
    uuid workspace_id FK
    int number "UK per project"
    string title
    text description
    enum status
    enum priority
    date due_date
    float position
    uuid assignee_id FK
    uuid reporter_id FK
    datetime completed_at
  }
  labels {
    uuid id PK
    uuid workspace_id FK
    string name "UK per workspace"
    string color
  }
  subtasks {
    uuid id PK
    uuid task_id FK
    string title
    bool is_done
    float position
  }
  comments {
    uuid id PK
    uuid task_id FK
    uuid author_id FK
    uuid parent_id FK
    text body
  }
  attachments {
    uuid id PK
    uuid task_id FK
    string filename
    string stored_name UK
    string content_type
    int size_bytes
  }
  notifications {
    uuid id PK
    uuid user_id FK
    enum type
    string title
    bool is_read
  }
  activity_logs {
    uuid id PK
    uuid workspace_id FK
    uuid project_id FK
    uuid task_id FK
    uuid actor_id FK
    string action
    string summary
  }
```

Highlights: composite indexes on the hot paths (`tasks(workspace_id, assignee_id)`, `(workspace_id, due_date)`, `(workspace_id, status)`, `comments(task_id, created_at)`, `activity_logs(project_id, created_at)`), unique constraints that encode business rules (`(workspace_id, user_id)`, `(project_id, number)`), `ON DELETE CASCADE` down the tenant tree, `SET NULL` for the task assignee and activity actor. The full schema is in `backend/alembic/versions/0001_initial_schema.py`; tables are **never** auto-created.

## Directory structure

```
taskflow/
├── backend/
│   ├── app/
│   │   ├── api/          deps.py (DI + auth contexts), v1/ routers (auth, workspaces, projects, tasks, notifications, realtime, dev)
│   │   ├── core/         config, security (JWT/Argon2), exceptions, logging, rate_limit, redis, denylist
│   │   ├── db/           engine/session, declarative base, after-commit hooks
│   │   ├── models/       SQLAlchemy models + enums
│   │   ├── repositories/ SQL access layer
│   │   ├── schemas/      Pydantic request/response models
│   │   ├── services/     business logic (auth, workspace, project, task, collab, insights, email)
│   │   ├── tasks/        Celery app, jobs, dispatch helper
│   │   ├── ws/           WebSocket connection manager + Redis pub/sub bridge
│   │   └── main.py       app factory, middleware, router mounting
│   ├── alembic/          migrations
│   ├── scripts/seed.py   demo data
│   └── tests/            pytest suite (82 tests)
├── frontend/src/
│   ├── components/       ui/ primitives, layout/, task/ (KanbanBoard, TaskDrawer, …)
│   ├── pages/            Dashboard, Projects, Project (board/list/overview/activity), MyTasks, Notifications, Members, Settings, auth
│   ├── hooks/            TanStack Query hooks, realtime bridge, workspace resolution
│   ├── lib/              axios client (single-flight refresh), socket client, board logic, validation
│   └── store/            Zustand (auth, ui)
├── e2e/                  Playwright specs
├── nginx/default.conf    SPA + /api + WebSocket proxy
├── docker-compose.yml    dev stack (seeds demo data)
├── docker-compose.prod.yml
└── .github/workflows/ci.yml
```

## API reference

Interactive docs: **http://localhost:8080/api/docs** (Swagger) and `/api/redoc`. All routes live under `/api/v1`. Errors share one envelope:

```json
{ "error": { "code": "validation_error", "message": "…", "details": [ … ] } }
```

Lists return `{ "items": [], "total": 0, "page": 1, "page_size": 20 }`.

| Group | Endpoints |
|---|---|
| **Auth** | `POST /auth/register` · `/auth/login` · `/auth/refresh` · `/auth/logout` · `/auth/forgot-password` · `/auth/reset-password` · `/auth/change-password` · `GET/PATCH /auth/me` |
| **Workspaces** | `GET/POST /workspaces` · `GET/PATCH/DELETE /workspaces/{id}` · `GET /workspaces/{id}/members` · `PATCH/DELETE …/members/{member_id}` |
| **Invitations** | `GET/POST /workspaces/{id}/invitations` · `DELETE …/invitations/{inv_id}` · `POST /invitations/accept` |
| **Labels** | `GET/POST /workspaces/{id}/labels` |
| **Projects** | `GET/POST /workspaces/{id}/projects` · `GET/PATCH/DELETE …/projects/{pid}` · `POST/DELETE …/projects/{pid}/members[/{user_id}]` · `GET …/projects/{pid}/activity` |
| **Board & tasks (project)** | `GET …/projects/{pid}/board` · `GET/POST …/projects/{pid}/tasks` (filters: `status`, `priority`, `assignee_id`, `unassigned`, `label_id`, `due_before`, `due_after`, `overdue`, `q`, `sort`, `order`, `page`, `page_size`) |
| **Task** | `GET/PATCH/DELETE /tasks/{id}` · `POST /tasks/{id}/move` · `POST/DELETE /tasks/{id}/dependencies[/{dep_id}]` · `POST/PATCH/DELETE /tasks/{id}/subtasks[/{sid}]` |
| **Collaboration** | `GET/POST /tasks/{id}/comments` · `PATCH/DELETE …/comments/{cid}` · `GET/POST /tasks/{id}/attachments` · `GET …/attachments/{aid}/download` · `DELETE …/attachments/{aid}` |
| **Workspace-wide** | `GET /workspaces/{id}/dashboard` · `/search?q=` · `/activity` · `/tasks?assignee=me` |
| **Notifications** | `GET /notifications` · `GET /notifications/unread-count` · `POST /notifications/read-all` · `POST /notifications/{id}/read` |
| **Realtime / meta** | `WS /api/v1/ws` · `GET /api/health` · `GET /api/v1/dev/outbox` (development only) |

Example:

```bash
TOKEN=$(curl -s localhost:8080/api/v1/auth/login -H 'content-type: application/json' \
  -d '{"email":"alice@taskflow.dev","password":"Password123!"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')
curl -s localhost:8080/api/v1/workspaces -H "Authorization: Bearer $TOKEN"
```

## Installation & running

### Fastest: Docker Compose (recommended)

```bash
git clone https://github.com/suryansh-singhal/TaskFlow.git
cd TaskFlow
docker compose up --build
# open http://localhost:8080   (API docs: http://localhost:8080/api/docs)
```

This starts PostgreSQL, Redis, a one-shot `migrate` job (runs `alembic upgrade head` and seeds demo data), the API, a Celery worker, Celery beat, and the Nginx-served frontend. Stop with `Ctrl-C`; reset everything with `docker compose down -v`.

### Without Docker (hot reload)

Prerequisites: Python 3.12+, Node 20+, PostgreSQL 16, Redis 7 (Redis is optional for the API — it falls back to in-memory — but required for Celery).

```bash
# 1) database
createdb taskflow            # or: docker run -d -p 5432:5432 -e POSTGRES_USER=taskflow -e POSTGRES_PASSWORD=taskflow -e POSTGRES_DB=taskflow postgres:16-alpine

# 2) backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example .env
alembic upgrade head
python -m scripts.seed
uvicorn app.main:app --reload                                        # :8000
celery -A app.tasks.celery_app.celery_app worker -l info             # optional, second terminal
celery -A app.tasks.celery_app.celery_app beat -l info               # optional, third terminal

# 3) frontend
cd ../frontend
npm install
npm run dev                                                          # :5173, proxies /api → :8000
```

## Environment configuration

All settings are environment variables (see [`.env.example`](.env.example) and `backend/app/core/config.py`). Highlights:

| Variable | Purpose | Default |
|---|---|---|
| `ENVIRONMENT` | `development` enables `/api/v1/dev/*`; `production` enforces a strong `SECRET_KEY` | `development` |
| `SECRET_KEY` | JWT signing key — **required & ≥32 chars in production** (app refuses to boot otherwise) | dev-only value |
| `DATABASE_URL` | SQLAlchemy URL (`postgresql+psycopg://…`) | local Postgres |
| `REDIS_URL`, `CELERY_BROKER_URL` | Redis for pub/sub, limits, denylist, Celery | local Redis |
| `ACCESS_TOKEN_EXPIRE_MINUTES` / `REFRESH_TOKEN_EXPIRE_DAYS` | Token lifetimes | `15` / `7` |
| `CORS_ORIGINS` | Comma-separated allowed origins | localhost dev ports |
| `FRONTEND_URL` | Base URL used in invitation/reset links | `http://localhost:8080` |
| `UPLOAD_DIR`, `MAX_UPLOAD_BYTES` | Attachment storage and size cap | `/tmp/…`, 5 MB |
| `RATE_LIMIT_*` | `"count/window-seconds"` per sensitive endpoint group | `10/60` |

For production copy [`.env.production.example`](.env.production.example) → `.env` and generate secrets with `openssl rand -hex 32`.

## Docker setup

| Service | Image | Role |
|---|---|---|
| `db` | postgres:16-alpine | Data (named volume, healthcheck) |
| `redis` | redis:7-alpine | Pub/sub, rate limits, denylist, Celery broker |
| `migrate` | backend image | `alembic upgrade head` + seed, then exits |
| `api` | backend image (non-root) | FastAPI via uvicorn, `--proxy-headers` |
| `worker` / `beat` | backend image | Celery worker and scheduler |
| `web` | nginx:1.27 + built SPA | Static files, `/api` reverse proxy, WebSocket upgrade, port **8080** |

Production variant: `docker compose -f docker-compose.prod.yml --env-file .env up -d --build` (no seeding, no dev endpoints, Redis password, DB/Redis unpublished).

## Testing

```bash
# Backend — 82 tests; uses SQLite by default (schema built by the real Alembic migration).
cd backend && pip install -r requirements-dev.txt && pytest -q
# …or against PostgreSQL, as CI does:
TEST_DATABASE_URL=postgresql+psycopg://taskflow:taskflow@localhost:5432/taskflow_test pytest -q

# Frontend unit/component tests (Vitest + Testing Library) and type-check
cd frontend && npm install && npm test && npm run lint

# End-to-end (needs the Compose stack running on :8080)
docker compose up -d --build --wait
cd e2e && npm install && npx playwright install chromium && npx playwright test
```

Backend coverage: authentication (rotation, reuse detection, logout/denylist, reset flow, rate limit), authorization and **cross-workspace isolation**, workspace/project/task CRUD, assignment rules, validation, dependencies, comments/mentions, attachments, analytics, and WebSocket auth/subscription/broadcast. Frontend: board move logic (`computeMove`), validation helpers, login/register forms, task card, confirm dialog. E2E: register → login → create workspace → create project → create/update/assign task → "My tasks".

## Demo credentials

Seeded automatically by `docker compose up` (or `python -m scripts.seed`). Password for all: **`Password123!`**

| Email | Role |
|---|---|
| alice@taskflow.dev | Owner |
| bob@taskflow.dev | Admin |
| carol@taskflow.dev | Member |
| dave@taskflow.dev | Member |

The workspace contains 3 projects with ~40 tasks, labels, checklists, comments, and dependencies. Tip: sign in as Alice in one window and Bob in another and drag a card to watch the live sync.
Password-reset and invitation emails aren't sent in development — open `http://localhost:8080/api/v1/dev/outbox` to find the links.

## Screenshots

Dark theme shown (a light theme is built in; toggle it from the top bar). Demo data is seeded automatically.

| Dashboard | Analytics |
|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Team productivity and project progress](docs/screenshots/analytics.png) |

| Projects | My tasks |
|---|---|
| ![Projects](docs/screenshots/projects.png) | ![My tasks with upcoming deadlines](docs/screenshots/my-tasks.png) |

| Notification centre |
|---|
| ![Notifications](docs/screenshots/notifications.png) |

<!-- Add these two once captured — they are the most important ones:
![Kanban board](docs/screenshots/board.png)
![Task detail drawer](docs/screenshots/task-drawer.png)
-->

## Deploying to a cloud VM

Cheapest path that still shows real DevOps: one small VM (e.g. a 2 GB DigitalOcean/Hetzner/AWS Lightsail instance, ~$5–12/mo).

1. Install Docker; clone the repo; `cp .env.production.example .env` and fill it in (`PUBLIC_URL` must match the exact origin).
2. `docker compose -f docker-compose.prod.yml --env-file .env up -d --build`
3. Put TLS in front: simplest is [Caddy](https://caddyserver.com) reverse-proxying `taskflow.example.com → localhost:80` (automatic HTTPS). WebSockets work through it unchanged.
4. Backups: `docker compose exec db pg_dump -U $POSTGRES_USER $POSTGRES_DB > backup.sql` on a cron.

Managed alternative: Render/Railway/Fly.io — deploy `backend/Dockerfile` as three services (web, worker, beat), attach managed Postgres + Redis, and host the frontend build as a static site with `/api` rewritten to the API. Cloud-specific config is intentionally not committed.

## Project status & honest limitations

**Done:** all 15 stages of the brief are implemented as source — backend (auth, workspaces, projects, tasks, collaboration, insights, WebSockets, Celery), Alembic migration, seed script, 82 backend tests, React frontend (all pages listed above), Vitest tests, Playwright specs, Dockerfiles, Compose (dev + prod), Nginx, CI.

**Verified in the authoring environment:** all Python compiles; Docker Compose files and the CI workflow validate (`docker compose config`, YAML parse); all frontend TS/TSX parses and every import/named export resolves under an esbuild bundle; the drag-and-drop move algorithm passes its unit assertions when run standalone.

**Not verified (the authoring sandbox had no network, so `pip`/`npm` installs and image pulls were impossible):**
* `pytest`, `vitest`, Playwright and `docker compose up` have **not been run**. Expect to fix small issues on first run — most likely dependency-version nits, a type error under `tsc --strict`, or a selector in the e2e spec. Start with `pytest -q`, then `npm run lint && npm test`, then `docker compose up --build`.
* No `package-lock.json` is committed; run `npm install` once in `frontend/` and `e2e/` and commit the lockfiles (CI/Docker fall back to `npm install` meanwhile).
* No screenshots yet.

**Known design limitations (deliberate):**
* Tokens are kept in `localStorage` (simple, but exposed to XSS); the hardened alternative is an httpOnly refresh cookie + in-memory access token.
* Email is a development outbox, not SMTP; swap `services/email.py` for a real provider.
* Attachments use local disk (a volume); S3-compatible storage would be the next step for multi-node deployments.
* Presence is a Redis hash with TTL (in-memory fallback without Redis) — good enough for a demo, not a heartbeat-based presence service. The shadcn/ui components are hand-authored in its style rather than generated by the CLI.
* Comment editing exists in the API but the UI exposes add/delete only; label creation is API-only.

## Future improvements
* Cursor-based pagination for very large task lists; full-text search with PostgreSQL `tsvector`
* Custom board columns, WIP limits, sprints/burndown
* Row-level security in PostgreSQL as defence-in-depth for tenancy
* OpenTelemetry tracing + Prometheus metrics; Sentry
* SSO (OAuth/OIDC), 2FA, audit-log export
* Webhooks and a public API-key scheme; Slack/GitHub integrations
* Optimistic concurrency (ETags) for simultaneous edits to the same task

## Resume bullets
* Built **TaskFlow**, a multi-tenant project-management platform (FastAPI, SQLAlchemy 2.0, PostgreSQL, React/TypeScript) with a layered routes → services → repositories architecture and 80+ automated backend tests.
* Designed JWT authentication with **refresh-token rotation and reuse detection**, access-token revocation via a Redis denylist, Argon2id hashing, and rate-limited auth endpoints.
* Enforced **tenant isolation** at the resource level through chained dependency-injected contexts (workspace → project → task), with dedicated cross-workspace isolation tests.
* Implemented **real-time Kanban collaboration** with WebSockets and Redis pub/sub (multi-worker safe, post-commit event emission, presence), plus drag-and-drop ordering using **fractional indexing** for O(1) moves.
* Modelled a normalized PostgreSQL schema (17 tables) with Alembic migrations, composite indexes for hot queries, and N+1-free eager-loaded list endpoints with filtering, sorting and pagination.
* Added Celery workers/beat for notifications, deadline reminders and token cleanup; containerised the stack with Docker Compose + Nginx and set up GitHub Actions (Postgres/Redis services, migration up/down check, frontend build, Playwright e2e).

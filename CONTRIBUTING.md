# Contributing to TaskFlow

## Workflow
1. Branch from `main`: `git checkout -b feat/short-description`.
2. Keep commits small and use [Conventional Commits](https://www.conventionalcommits.org): `feat(tasks): add dependency cycle check`, `fix(auth): …`, `test: …`, `docs: …`.
3. Open a PR; CI (backend tests on Postgres, frontend lint/test/build, Playwright e2e) must be green.

## Local setup
See the README ("Installation & running"). Quick check before pushing:

```bash
cd backend  && pytest -q
cd frontend && npm run lint && npm test
```

## Backend conventions
* **Layering:** routers stay thin → business rules in `services/` → SQL only in `repositories/`. Never query the DB from a router.
* **Authorization:** every workspace-scoped route must depend on `workspace_ctx` / `project_ctx` / `task_ctx` from `api/deps.py`. Resources in other workspaces must return **404**. Add a case to `tests/test_isolation.py` for any new resource.
* **Errors:** raise `AppError` subclasses (`NotFoundError`, `ForbiddenError`, …); don't build error JSON by hand.
* **Side effects:** emit WebSocket events and enqueue Celery jobs through the after-commit helpers so they only fire for committed data.
* **Schema changes:** add an Alembic revision (`alembic revision -m "…"`), never rely on `create_all`; include a working `downgrade()`.
* **Secrets:** read from settings/env only; nothing hard-coded.

## Frontend conventions
* Server state lives in TanStack Query (`hooks/queries.ts`); Zustand is for client-only state (auth tokens, theme, active workspace).
* Reuse components from `components/ui` before adding new ones; support light and dark themes via CSS variables.
* Every list needs a loading skeleton and an empty state; every destructive action needs a `ConfirmDialog`.
* Pure logic (like drag-and-drop ordering) goes in `lib/` with unit tests.

## Tests
New behaviour needs tests: a pytest case for API changes (happy path + permission failure + validation), a Vitest test for non-trivial UI logic, and an e2e step only for critical user journeys.

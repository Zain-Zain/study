# Phase 2 — Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A running FastAPI backend and React frontend, talking to each other, with a migrated SQLite database, a user-scoped data model, one real end-to-end feature (subjects), and the app shell and navigation.

**Architecture:** FastAPI app factory with thin routers over a service layer and SQLAlchemy 2 (sync) models; Alembic migrations run at startup; every user-owned row carries `user_id`, and a single local user is used until Phase 9 adds login. The Vite frontend proxies `/api` to the backend, uses TanStack Query for loading/error states, and Tailwind v4 with CSS design tokens.

**Tech Stack:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy 2, Alembic, pydantic-settings, pytest, httpx, ruff · React 19, TypeScript, Vite, Tailwind CSS v4 (`@tailwindcss/vite`), react-router, @tanstack/react-query, lucide-react, @fontsource fonts, Vitest.

**Spec:** `docs/superpowers/specs/2026-11-26-lecture-study-design.md`

## Global Constraints

- Python interpreter: `/opt/homebrew/bin/python3.12`; virtualenv at `backend/.venv`.
- No LLM provider other than Anthropic. Default model string: `claude-haiku-5-5`.
- The Anthropic key lives only in `backend/.env` (git-ignored). The frontend never reads it or calls Anthropic.
- Every user-owned table has a non-null `user_id` foreign key; every query filters by the current user.
- Error responses always have the shape `{"error": {"code": str, "message": str}}` (plus `"fields"` for validation errors).
- Palette: background `#FAF9F6`, secondary background `#F3F2EE`, ink `#18181B`, 1px neutral borders, forest-green accent. No purple/indigo gradients, neon, blobs, emoji icons, oversized rounded cards. Icons from lucide-react only.
- Fonts are self-hosted (@fontsource), never loaded from a third-party CDN.
- No mock data in the UI. A section not built yet shows an honest empty state that says which phase adds it.
- Commits: no AI co-author trailers.

## Review Focus

1. **Backend unreachable while the frontend runs** → the UI shows a clear "Can't reach the server" message with the start command, not a blank page or a spinner forever. (Task 4 test, Task 5 browser check.)
2. **Missing `backend/.env` or no `ANTHROPIC_API_KEY`** → the backend still starts; `/api/health` reports `ai.configured: false`; Settings explains how to add the key. (Task 1 test.)
3. **Restarting the backend** → subjects created before the restart are still there. (Task 2 test with two app instances on one DB file.)
4. **Odd subject names** — whitespace-only, 200 characters, "Biology" vs " biology " → 422 for empty/too long, trimmed storage, 409 for case-insensitive duplicates. (Task 3 tests.)
5. **IDs that don't exist or belong to another user** → 404 `not_found`, never 500 and never another user's data. (Task 3 tests.)

---

## File Structure

```
lecture-study/
├── .gitignore
├── README.md
├── .vscode/tasks.json, .vscode/launch.json
├── backend/
│   ├── .env.example
│   ├── requirements.txt, requirements-dev.txt
│   ├── alembic.ini
│   ├── migrations/env.py, migrations/script.py.mako, migrations/versions/0001_users_subjects.py
│   ├── app/
│   │   ├── main.py              create_app(), lifespan (migrate + ensure local user)
│   │   ├── core/config.py       Settings, get_settings()
│   │   ├── core/errors.py       AppError, exception handlers
│   │   ├── core/logging.py      configure_logging()
│   │   ├── db.py                engine, SessionLocal, Base, get_db, run_migrations()
│   │   ├── deps.py              get_current_user()
│   │   ├── models/__init__.py, models/user.py, models/subject.py
│   │   ├── schemas/subject.py
│   │   ├── services/users.py, services/subjects.py
│   │   └── api/router.py, api/health.py, api/subjects.py
│   └── tests/conftest.py, test_health.py, test_persistence.py, test_subjects.py
└── frontend/
    ├── package.json, vite.config.ts, tsconfig*.json, index.html
    └── src/
        ├── main.tsx, App.tsx
        ├── styles/index.css                 Tailwind import + @theme tokens
        ├── services/api.ts, services/api.test.ts
        ├── services/subjects.ts             typed calls + query hooks
        ├── types/api.ts
        ├── components/layout/AppShell.tsx, Sidebar.tsx
        ├── components/ui/Button.tsx, EmptyState.tsx, ErrorNotice.tsx, Spinner.tsx
        └── pages/DashboardPage.tsx, LibraryPage.tsx, StudyPage.tsx, QuizPage.tsx,
            AssistantPage.tsx, UsagePage.tsx, SettingsPage.tsx, NotFoundPage.tsx
```

---

### Task 1: Backend skeleton, config and health endpoint

**Files:**
- Create: `.gitignore`, `backend/.env.example`, `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/app/__init__.py`, `backend/app/main.py`, `backend/app/core/__init__.py`, `backend/app/core/config.py`, `backend/app/core/errors.py`, `backend/app/core/logging.py`, `backend/app/api/__init__.py`, `backend/app/api/router.py`, `backend/app/api/health.py`, `backend/tests/__init__.py`, `backend/tests/conftest.py`
- Test: `backend/tests/test_health.py`

**Interfaces:**
- Produces:
  - `class Settings(BaseSettings)` with fields `database_url: str` (default `sqlite:///<backend>/data/app.db`), `uploads_dir: Path` (default `<backend>/data/uploads`), `cors_origins: list[str]` (default `["http://localhost:5173", "http://127.0.0.1:5173"]`), `anthropic_api_key: SecretStr | None = None`, `anthropic_model: str = "claude-haiku-5-5"`, `app_monthly_budget_usd: float = 5.0`, `user_monthly_budget_usd: float = 0.25`, `log_level: str = "INFO"`. Reads `backend/.env`; env vars override.
  - `get_settings() -> Settings` (lru_cached).
  - `class AppError(Exception)` with `__init__(self, status_code: int, code: str, message: str)`; `register_error_handlers(app: FastAPI) -> None` covering `AppError`, `RequestValidationError` (422, code `validation_error`, `fields: {loc: msg}`), `StarletteHTTPException` (code `http_<status>`), and unhandled `Exception` (500, code `internal_error`, generic message, logged with traceback).
  - `create_app(settings: Settings | None = None) -> FastAPI`; all routes under `/api`; docs at `/docs`. `app/main.py` also exposes module-level `app = create_app()` for Uvicorn.
  - `GET /api/health` → `{"status": "ok", "ai": {"configured": bool, "model": str}}`. (Task 2 adds `"database"`.)
  - Test fixtures in `conftest.py`: `settings` (`Settings(_env_file=None, database_url=f"sqlite:///{tmp_path}/app.db", uploads_dir=tmp_path / "uploads", anthropic_api_key=None)`, so a developer's real `.env` never leaks into tests) and `client` (`TestClient(create_app(settings))` used as a context manager).

- [ ] **Step 1: Create venv and dependency files**

Run: `cd backend && /opt/homebrew/bin/python3.12 -m venv .venv && .venv/bin/pip install -U pip`
`requirements.txt`: `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `alembic`, `pydantic-settings`. `requirements-dev.txt`: `-r requirements.txt`, `pytest`, `httpx`, `ruff`. Install with `.venv/bin/pip install -r requirements-dev.txt`, then pin every top-level line to the installed version (`==`).
`.gitignore` must cover: `backend/.venv/`, `backend/.env`, `backend/data/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `frontend/node_modules/`, `frontend/dist/`, `.DS_Store`.
`backend/.env.example`: every Settings field, with `ANTHROPIC_API_KEY=` left blank and a comment pointing to `https://platform.claude.com/settings/keys`.

- [ ] **Step 2: Write the failing tests** (`backend/tests/test_health.py`)

```python
def test_health_reports_ai_not_configured_without_key(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["ai"] == {"configured": False, "model": "claude-haiku-5-5"}

def test_health_reports_ai_configured_with_key(settings):
    from fastapi.testclient import TestClient
    from app.main import create_app
    s = settings.model_copy(update={"anthropic_api_key": "sk-test"})
    with TestClient(create_app(s)) as c:
        assert c.get("/api/health").json()["ai"]["configured"] is True

def test_unknown_route_uses_error_shape(client):
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "http_404", "message": "Not Found"}}

def test_key_never_appears_in_health(settings):
    from fastapi.testclient import TestClient
    from app.main import create_app
    s = settings.model_copy(update={"anthropic_api_key": "sk-secret-value"})
    with TestClient(create_app(s)) as c:
        assert "sk-secret-value" not in c.get("/api/health").text
```

(`model_copy` with a plain string for a `SecretStr` field: wrap it as `SecretStr("sk-test")` in the test if validation is not applied by `model_copy`.)

- [ ] **Step 3: Run to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_health.py -v`
Expected: FAIL / ERROR (`app.main` not found).

- [ ] **Step 4: Implement** config, errors, logging, `create_app`, router and health route as specified in Interfaces. CORS middleware uses `settings.cors_origins`, credentials allowed, methods/headers `*`. `create_app` stores the settings on `app.state.settings`; routes read it from there (not from `get_settings()`), so tests can inject settings.

- [ ] **Step 5: Run to verify pass**

Run: `cd backend && .venv/bin/pytest -v && .venv/bin/ruff check app tests`
Expected: 4 passed; ruff: `All checks passed!`

- [ ] **Step 6: Commit**

```bash
git add .gitignore backend
git commit -m "Add FastAPI skeleton with settings, error format and health endpoint"
```

---

### Task 2: Database, migrations, users and the local user

**Files:**
- Create: `backend/app/db.py`, `backend/app/deps.py`, `backend/app/models/__init__.py`, `backend/app/models/user.py`, `backend/app/models/subject.py`, `backend/app/services/__init__.py`, `backend/app/services/users.py`, `backend/alembic.ini`, `backend/migrations/env.py`, `backend/migrations/script.py.mako`, `backend/migrations/versions/0001_users_subjects.py`
- Modify: `backend/app/main.py` (lifespan), `backend/app/api/health.py` (database check)
- Test: `backend/tests/test_persistence.py`

**Interfaces:**
- Consumes: `Settings`, `create_app` (Task 1).
- Produces:
  - `class Base(DeclarativeBase)`; `make_engine(database_url: str) -> Engine` (SQLite: `check_same_thread=False`, and on connect `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL`); `app.state.engine` and `app.state.session_factory` set in the lifespan.
  - `get_db(request: Request) -> Iterator[Session]` FastAPI dependency.
  - `run_migrations(database_url: str) -> None` — creates the parent directory for a SQLite file, then runs Alembic `upgrade head` programmatically (`alembic.ini` at `backend/`, `sqlalchemy.url` set from the argument).
  - `User` model: table `users`; `id: int` PK; `email: str | None` unique; `password_hash: str | None`; `is_local: bool` default False; `monthly_budget_usd: float`; `created_at: datetime` (UTC, server default).
  - `Subject` model: table `subjects`; `id: int` PK; `user_id: int` FK `users.id` `ON DELETE CASCADE`, indexed, not null; `name: str` (max 120); `name_key: str` (casefolded name); `created_at`, `updated_at` (UTC); `UniqueConstraint("user_id", "name_key")`.
  - `ensure_local_user(db: Session, budget_usd: float) -> User` — returns the single `is_local=True` user, creating it if missing (idempotent).
  - `get_current_user(request: Request, db: Session = Depends(get_db)) -> User` — returns the local user (id cached on `app.state.local_user_id`). Phase 9 replaces its body with session-cookie auth; no other code changes.
  - Health gains `"database": "ok"` (runs `SELECT 1`; on failure returns 503 with the error shape, code `database_unavailable`).
  - Lifespan order: `configure_logging` → `run_migrations` → engine/session factory → `ensure_local_user` → ensure `uploads_dir` exists.

- [ ] **Step 1: Write the failing tests** (`backend/tests/test_persistence.py`)

```python
from fastapi.testclient import TestClient
from app.main import create_app

def test_database_created_and_migrated(settings):
    with TestClient(create_app(settings)) as c:
        assert c.get("/api/health").json()["database"] == "ok"
    db_path = settings.database_url.removeprefix("sqlite:///")
    import sqlite3
    tables = {r[0] for r in sqlite3.connect(db_path).execute(
        "select name from sqlite_master where type='table'")}
    assert {"users", "subjects", "alembic_version"} <= tables

def test_local_user_created_once_across_restarts(settings):
    for _ in range(2):
        with TestClient(create_app(settings)):
            pass
    import sqlite3
    db_path = settings.database_url.removeprefix("sqlite:///")
    count = sqlite3.connect(db_path).execute(
        "select count(*) from users where is_local = 1").fetchone()[0]
    assert count == 1
```

(The Review Focus item 3 test — subjects survive a restart — is added in Task 3, where subjects can be created.)

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_persistence.py -v`
Expected: FAIL (`KeyError: 'database'` / no tables).

- [ ] **Step 3: Implement** `db.py`, models, Alembic setup and migration `0001_users_subjects` (hand-written or autogenerated then reviewed; must use `render_as_batch=True` in `env.py` so later SQLite migrations can alter tables), `services/users.py`, `deps.py`, lifespan and health changes.

- [ ] **Step 4: Run to verify pass**

Run: `cd backend && .venv/bin/pytest -v && .venv/bin/ruff check app tests`
Expected: all passed (6); ruff clean.

- [ ] **Step 5: Commit**

```bash
git add backend
git commit -m "Add SQLite database, Alembic migrations and local user"
```

---

### Task 3: Subjects API

**Files:**
- Create: `backend/app/schemas/__init__.py`, `backend/app/schemas/subject.py`, `backend/app/services/subjects.py`, `backend/app/api/subjects.py`
- Modify: `backend/app/api/router.py`
- Test: `backend/tests/test_subjects.py`

**Interfaces:**
- Consumes: `get_db`, `get_current_user`, `Subject`, `User`, `AppError` (Tasks 1–2).
- Produces:
  - Schemas: `SubjectCreate(name: str)`, `SubjectUpdate(name: str)` — name stripped, 1–120 chars after stripping; `SubjectOut(id: int, name: str, created_at: datetime, updated_at: datetime)`.
  - Service functions (all take `db: Session, user: User` first): `list_subjects(db, user) -> list[Subject]` (ordered by `name_key`), `create_subject(db, user, name: str) -> Subject`, `rename_subject(db, user, subject_id: int, name: str) -> Subject`, `delete_subject(db, user, subject_id: int) -> None`. Not-found or other user's id → `AppError(404, "not_found", "Subject not found.")`. Duplicate name (case-insensitive) → `AppError(409, "subject_exists", "You already have a subject called '<name>'.")`.
  - Routes: `GET /api/subjects` → 200 `list[SubjectOut]`; `POST /api/subjects` → 201 `SubjectOut`; `PATCH /api/subjects/{subject_id}` → 200 `SubjectOut`; `DELETE /api/subjects/{subject_id}` → 204.

- [ ] **Step 1: Write the failing tests** (`backend/tests/test_subjects.py`)

```python
def test_create_list_rename_delete(client):
    r = client.post("/api/subjects", json={"name": "  Operating Systems  "})
    assert r.status_code == 201
    s = r.json(); assert s["name"] == "Operating Systems"
    assert [x["name"] for x in client.get("/api/subjects").json()] == ["Operating Systems"]
    r = client.patch(f"/api/subjects/{s['id']}", json={"name": "OS"})
    assert r.status_code == 200 and r.json()["name"] == "OS"
    assert client.delete(f"/api/subjects/{s['id']}").status_code == 204
    assert client.get("/api/subjects").json() == []

def test_list_is_sorted_case_insensitively(client):
    for n in ["databases", "Algorithms", "compilers"]:
        client.post("/api/subjects", json={"name": n})
    assert [x["name"] for x in client.get("/api/subjects").json()] == ["Algorithms", "compilers", "databases"]

def test_duplicate_name_case_insensitive_is_409(client):
    client.post("/api/subjects", json={"name": "Biology"})
    r = client.post("/api/subjects", json={"name": " biology "})
    assert r.status_code == 409 and r.json()["error"]["code"] == "subject_exists"

def test_rename_to_existing_name_is_409(client):
    client.post("/api/subjects", json={"name": "A"})
    b = client.post("/api/subjects", json={"name": "B"}).json()
    assert client.patch(f"/api/subjects/{b['id']}", json={"name": "a"}).status_code == 409

def test_rename_same_subject_change_case_is_allowed(client):
    s = client.post("/api/subjects", json={"name": "biology"}).json()
    r = client.patch(f"/api/subjects/{s['id']}", json={"name": "Biology"})
    assert r.status_code == 200 and r.json()["name"] == "Biology"

def test_blank_and_too_long_names_are_422(client):
    for bad in ["", "   ", "x" * 121]:
        r = client.post("/api/subjects", json={"name": bad})
        assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"
    assert client.post("/api/subjects", json={"name": "x" * 120}).status_code == 201

def test_missing_ids_are_404(client):
    assert client.patch("/api/subjects/9999", json={"name": "x"}).json()["error"]["code"] == "not_found"
    assert client.delete("/api/subjects/9999").status_code == 404

def test_other_users_subject_is_404(client, settings):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.models import Subject, User
    engine = create_engine(settings.database_url)
    with Session(engine) as db:
        other = User(email="other@example.test", is_local=False, monthly_budget_usd=0.25)
        db.add(other); db.flush()
        subj = Subject(user_id=other.id, name="Secret", name_key="secret")
        db.add(subj); db.commit(); sid = subj.id
    assert client.get("/api/subjects").json() == []
    assert client.patch(f"/api/subjects/{sid}", json={"name": "Mine"}).status_code == 404
    assert client.delete(f"/api/subjects/{sid}").status_code == 404

def test_subjects_survive_restart(settings):
    from fastapi.testclient import TestClient
    from app.main import create_app
    with TestClient(create_app(settings)) as c:
        c.post("/api/subjects", json={"name": "Networks"})
    with TestClient(create_app(settings)) as c:
        assert [x["name"] for x in c.get("/api/subjects").json()] == ["Networks"]
```

- [ ] **Step 2: Run to verify failure**

Run: `cd backend && .venv/bin/pytest tests/test_subjects.py -v`
Expected: FAIL (404 on `/api/subjects`).

- [ ] **Step 3: Implement** schemas, service and routes. Duplicate detection: query by `(user_id, name_key)` excluding the subject being renamed, and also catch `IntegrityError` on commit (race) and convert to the same 409.

- [ ] **Step 4: Run to verify pass**

Run: `cd backend && .venv/bin/pytest -v && .venv/bin/ruff check app tests`
Expected: all passed (15); ruff clean.

- [ ] **Step 5: Commit**

```bash
git add backend
git commit -m "Add subjects API with per-user scoping"
```

---

### Task 4: Frontend scaffold, design tokens and API client

**Files:**
- Create: `frontend/` via `npm create vite@latest frontend -- --template react-ts`, then remove the template's demo assets/CSS; `frontend/src/styles/index.css`, `frontend/src/types/api.ts`, `frontend/src/services/api.ts`, `frontend/src/services/api.test.ts`
- Modify: `frontend/vite.config.ts`, `frontend/package.json`, `frontend/index.html`, `frontend/src/main.tsx`

**Interfaces:**
- Produces:
  - `class ApiError extends Error` with `status: number` (0 for network failure), `code: string` (`"network_error"` when the server can't be reached), `fields?: Record<string, string>`.
  - `apiFetch<T>(path: string, init?: RequestInit): Promise<T>` — prefixes `/api`, sends/accepts JSON, returns `undefined as T` for 204, throws `ApiError` built from the `{"error": {...}}` body, and for a non-JSON/proxy error body uses code `"http_<status>"`. A `fetch` rejection (backend down) → `ApiError(status 0, code "network_error", message "Can't reach the server. Is the backend running?")`. In dev, Vite's proxy answers 502/504 when the backend is down — treat 502/503/504 with a non-JSON body as `network_error` too.
  - Types in `types/api.ts`: `Health { status: string; database: string; ai: { configured: boolean; model: string } }`, `Subject { id: number; name: string; created_at: string; updated_at: string }`.
  - Vite: React plugin, `@tailwindcss/vite`, `server.proxy["/api"] = "http://127.0.0.1:8000"`, Vitest `environment: "jsdom"`.
  - `index.css`: `@import "tailwindcss";` and an `@theme` block defining colours `paper #FAF9F6`, `paper-2 #F3F2EE`, `ink #18181B`, `ink-muted #52525B`, `line #E4E2DC`, `accent #2F5D46`, `accent-hover #244A37`, `danger #9F2D20`; fonts `--font-sans: "IBM Plex Sans"`, `--font-serif: "Source Serif 4"`, `--font-mono: "IBM Plex Mono"`; radius default 4px. Body: `bg-paper text-ink font-sans`, base size 15px. Visible focus ring in `accent`. Check text/background pairs meet WCAG AA (use the better-colors skill); adjust `ink-muted`/`accent` only if they fail.
  - Packages: `react-router`, `@tanstack/react-query`, `lucide-react`, `tailwindcss`, `@tailwindcss/vite`, `@fontsource/ibm-plex-sans`, `@fontsource/ibm-plex-mono`, `@fontsource/source-serif-4`; dev: `vitest`, `jsdom`, `@testing-library/react`, `@testing-library/jest-dom`. Scripts: `dev`, `build` (`tsc -b && vite build`), `typecheck` (`tsc -b --noEmit` or equivalent), `test` (`vitest run`).

- [ ] **Step 1: Scaffold and install** (`npm create vite@latest frontend -- --template react-ts`, then `npm install` plus the packages above).

- [ ] **Step 2: Write the failing tests** (`frontend/src/services/api.test.ts`)

```ts
import { afterEach, describe, expect, it, vi } from "vitest";
import { apiFetch, ApiError } from "./api";

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

afterEach(() => vi.restoreAllMocks());

describe("apiFetch", () => {
  it("returns parsed JSON on success", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(200, { status: "ok" }));
    await expect(apiFetch("/health")).resolves.toEqual({ status: "ok" });
    expect(fetch).toHaveBeenCalledWith("/api/health", expect.anything());
  });
  it("throws ApiError with server code and message", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json(409, { error: { code: "subject_exists", message: "Already exists." } }));
    await expect(apiFetch("/subjects", { method: "POST" })).rejects.toMatchObject(
      { status: 409, code: "subject_exists", message: "Already exists." });
  });
  it("maps a failed fetch to network_error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));
    const err = await apiFetch("/health").catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 0, code: "network_error" });
  });
  it("maps a proxy 502 with a non-JSON body to network_error", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("Bad Gateway", { status: 502 }));
    await expect(apiFetch("/health")).rejects.toMatchObject({ code: "network_error" });
  });
  it("returns undefined for 204", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 204 }));
    await expect(apiFetch("/subjects/1", { method: "DELETE" })).resolves.toBeUndefined();
  });
});
```

- [ ] **Step 3: Run to verify failure**

Run: `cd frontend && npm test`
Expected: FAIL (cannot resolve `./api`).

- [ ] **Step 4: Implement** `api.ts`, `types/api.ts`, `index.css`, Vite config, font imports in `main.tsx` (weights 400/500/600 sans, 400/600 serif, 400 mono), `<title>Lecture Study</title>`.

- [ ] **Step 5: Verify**

Run: `cd frontend && npm test && npm run typecheck && npm run build`
Expected: 5 tests pass; no TypeScript errors; build writes `dist/`.

- [ ] **Step 6: Commit**

```bash
git add frontend
git commit -m "Scaffold frontend with design tokens and typed API client"
```

---

### Task 5: App shell, navigation and the Library (subjects) page

**Files:**
- Create: `frontend/src/App.tsx`, `frontend/src/components/layout/AppShell.tsx`, `frontend/src/components/layout/Sidebar.tsx`, `frontend/src/components/ui/Button.tsx`, `frontend/src/components/ui/EmptyState.tsx`, `frontend/src/components/ui/ErrorNotice.tsx`, `frontend/src/components/ui/Spinner.tsx`, `frontend/src/services/subjects.ts`, all files in `frontend/src/pages/`
- Modify: `frontend/src/main.tsx`
- Test: `frontend/src/pages/LibraryPage.test.tsx`

**Interfaces:**
- Consumes: `apiFetch`, `ApiError`, `Subject`, `Health` (Task 4); backend routes (Tasks 1–3).
- Produces:
  - `services/subjects.ts`: `useSubjects()`, `useCreateSubject()`, `useRenameSubject()`, `useDeleteSubject()` (TanStack Query; mutations invalidate `["subjects"]`); `useHealth()` (query key `["health"]`).
  - Routes: `/` Dashboard, `/library` Library, `/study` Study, `/quiz` Quiz, `/assistant` Assistant, `/usage` Usage, `/settings` Settings, `*` Not found.
  - Sidebar items with lucide icons (`LayoutDashboard`, `Library`, `Layers`, `ListChecks`, `MessageSquareText`, `Gauge`, `Settings`), active item marked with `aria-current="page"`. On narrow screens (< 768px) the sidebar collapses to a top bar with a menu button.
  - `ErrorNotice({ error }: { error: unknown })`: for `ApiError` with code `network_error`, shows "Can't reach the server" plus the backend start command in monospace; otherwise shows the error message.
  - `EmptyState({ title, body, action? })`.
  - Library page: list of subjects; "New subject" inline form (Enter submits, Esc cancels); rename inline; delete with a confirm step that names the subject. Server errors (409/422) shown next to the field. Loading, empty ("No subjects yet. Create one to start organising your lectures.") and error states.
  - Pages not built yet (Dashboard, Study, Quiz, Assistant, Usage) render `EmptyState` naming the phase that adds them (Dashboard → Phase 6, Study → Phase 6, Quiz → Phase 5, Assistant → Phase 7, Usage → Phase 4). Settings shows AI status from `useHealth()`: configured or "Add ANTHROPIC_API_KEY to backend/.env and restart the backend", plus the model name.
  - Follow the frontend-design and better-* skills: dense, small radii, 1px `line` borders, no shadows beyond a hairline, motion only for focus/hover colour changes.

- [ ] **Step 1: Write the failing tests** (`frontend/src/pages/LibraryPage.test.tsx`) — render `LibraryPage` inside `QueryClientProvider` (retries off) and `MemoryRouter`, mocking `fetch`:
  - `shows the empty state when there are no subjects` → `GET /api/subjects` returns `[]`; expect text "No subjects yet".
  - `lists subjects returned by the API` → returns two subjects; expect both names.
  - `shows the server's duplicate message after creating a duplicate` → POST returns 409 `subject_exists` with message "You already have a subject called 'Biology'."; type "Biology", press Enter; expect that message.
  - `shows the cannot-reach-server notice when fetch rejects` → fetch rejects; expect "Can't reach the server".

- [ ] **Step 2: Run to verify failure**

Run: `cd frontend && npm test`
Expected: FAIL (cannot resolve `./LibraryPage`).

- [ ] **Step 3: Implement** shell, sidebar, UI components, hooks and pages as specified.

- [ ] **Step 4: Verify automated checks**

Run: `cd frontend && npm test && npm run typecheck && npm run build`
Expected: all tests pass; no TypeScript errors; build succeeds.

- [ ] **Step 5: Verify in a real browser** — start backend (`cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000`; `app.main` must expose `app = create_app()`) and frontend (`cd frontend && npm run dev`), open `http://localhost:5173`:
  - create, rename, delete a subject; duplicate name shows the 409 message;
  - stop the backend → Library shows "Can't reach the server"; restart → data is still there;
  - keyboard only: Tab through sidebar and form, Enter/Esc work, focus ring visible;
  - 375px width: navigation usable, nothing overflows.
  Take screenshots of desktop and mobile Library.

- [ ] **Step 6: Commit**

```bash
git add frontend
git commit -m "Add app shell, navigation and subjects library page"
```

---

### Task 6: Developer workflow and README

**Files:**
- Create: `README.md`, `.vscode/tasks.json`, `.vscode/launch.json`
- Modify: `backend/app/main.py` only if `app = create_app()` is missing.

**Interfaces:**
- Produces:
  - VS Code task `Backend: dev` (`backend/.venv/bin/uvicorn app.main:app --reload --port 8000`, cwd `backend`), task `Frontend: dev` (`npm run dev`, cwd `frontend`), compound task `Dev: start all` running both; task `Backend: test`, `Frontend: test`.
  - `launch.json`: Python debug config for Uvicorn (`module: uvicorn`, args `app.main:app --reload --port 8000`, cwd `backend`, python `backend/.venv/bin/python`).
  - README sections: overview; stack; repo layout; prerequisites (Python 3.12 via Homebrew, Node 22); first-time setup (venv, `pip install -r requirements-dev.txt`, `cp .env.example .env`, `npm install`); start/stop (terminal commands and VS Code tasks; Ctrl+C stops); environment variables table (every Settings field); database (SQLite file at `backend/data/app.db`, migrations run on startup, how to create a new migration, how to reset); tests; API docs at `http://127.0.0.1:8000/docs`; cost controls summary with link to the design doc; "Status" list of what is built and what each later phase adds.

- [ ] **Step 1: Write** the VS Code files and README.

- [ ] **Step 2: Full verification from a clean state**

Run: `rm -rf backend/data && cd backend && .venv/bin/pytest -q && .venv/bin/ruff check app tests && cd ../frontend && npm test && npm run typecheck && npm run build`
Expected: all backend tests pass, ruff clean, all frontend tests pass, typecheck clean, build succeeds.

Then follow the README's "first-time setup" and "start" steps literally in a fresh terminal (backend on :8000, frontend on :5173), confirm `/docs` loads, `/api/health` returns `database: ok`, and a subject created in the UI survives a backend restart.

- [ ] **Step 3: Commit**

```bash
git add README.md .vscode backend
git commit -m "Add README and VS Code tasks for local development"
```

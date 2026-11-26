# Lecture Study

A website that turns university lecture PDFs into flashcards, cloze cards, quizzes and summaries, with a study assistant grounded in the slides. It uses a single model (Claude Haiku 5.5, `claude-haiku-5-5`) behind hard cost caps. It runs locally first; public deployment comes later.

Design and architecture: [docs/superpowers/specs/2026-11-26-lecture-study-design.md](docs/superpowers/specs/2026-11-26-lecture-study-design.md)

## Stack

- Backend: FastAPI, SQLAlchemy, Alembic, SQLite (Postgres planned for deployment). Python 3.12.
- Frontend: Vite, React, TypeScript, Tailwind v4, TanStack Query.
- AI: Anthropic API only, default model `claude-haiku-5-5`.

## Repo layout

```
backend/    FastAPI app (app/), Alembic migrations (migrations/), tests (tests/)
frontend/   Vite + React app (src/)
docs/       Design doc and plans
.vscode/    Tasks and debug config
```

## Prerequisites

- Python 3.12 (`brew install python@3.12`)
- Node 22 and npm

## First-time setup

From the repo root:

```bash
cd backend
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
cd ../frontend
npm install
```

### Anthropic API key

AI features arrive in Phase 4; the app runs without a key until then. When you need one:

1. Open the Anthropic Console, go to API keys, and create a key.
2. Put it in `backend/.env` as `ANTHROPIC_API_KEY=...`.
3. In the Console, keep a small prepaid balance and leave auto-reload off. This is the final cost backstop.

The key lives only in `backend/.env`, which is git-ignored. Never commit it, paste it into the frontend, or share it.

## Start and stop

Terminal 1 (backend, http://127.0.0.1:8000):

```bash
cd backend
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Terminal 2 (frontend, http://localhost:5173):

```bash
cd frontend
npm run dev
```

Open http://localhost:5173. Vite proxies `/api` to the backend. Stop either server with Ctrl+C.

In VS Code: run the task `Dev: start all` (Terminal > Run Task) to start both. Stop with Terminal > Terminate Task. Other tasks: `Backend: dev`, `Frontend: dev`, `Backend: test`, `Frontend: test`. The launch config `Backend: Uvicorn (debug)` runs the backend under the debugger; do not run it while `Backend: dev` is using port 8000.

## Environment variables

Set in `backend/.env` (template: `backend/.env.example`). All are optional; defaults are shown.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///<repo>/backend/data/app.db` (anchored to `backend/`, whatever the working directory) | Database connection string |
| `UPLOADS_DIR` | `<repo>/backend/data/uploads` (anchored) | Where uploaded PDFs are stored |
| `CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | Allowed browser origins (JSON list) |
| `ANTHROPIC_API_KEY` | unset | Anthropic key; blank counts as unset |
| `ANTHROPIC_MODEL` | `claude-haiku-5-5` | Model used for all AI calls |
| `APP_MONTHLY_BUDGET_USD` | `5.0` | Global monthly spend cap |
| `USER_MONTHLY_BUDGET_USD` | `0.25` | Per-user monthly spend cap |
| `LOG_LEVEL` | `INFO` | Log level |

`DATABASE_URL` and `UPLOADS_DIR` are commented out in `.env.example` because the defaults already live under `backend/data/` regardless of the working directory. If you override them with relative paths, those resolve against the working directory, so start the backend from `backend/`.

## Database

SQLite file at `backend/data/app.db`. Migrations run automatically when the backend starts.

Create a migration after changing models in `backend/app/models/`:

```bash
cd backend
.venv/bin/alembic revision --autogenerate -m "describe the change"
```

Review the generated file in `backend/migrations/versions/` before starting the app.

Reset all local data (this deletes subjects and uploads):

```bash
rm -rf backend/data
```

The database is recreated on next start.

## Uploading lectures

Open a subject and upload a PDF. Limits: PDF files only, at most 25 MB and 150 pages per file. Uploading the same file again, to any subject, opens the existing lecture, which stays in its original subject.

- Files live under `backend/data/uploads/<user id>/<lecture key>/`: the original `source.pdf` and a `slides/` folder with one full-size PNG and one thumbnail per slide.
- Processing runs in the background after the upload: text extraction and slide rendering. The lecture page shows a progress bar and its status (queued, processing, ready or failed). Jobs interrupted by a restart are picked up again.
- "Needs image reading" marks slides with little extractable text, mostly screenshots and diagrams. They are listed as warnings on the lecture. Reading them with Claude arrives in Phase 4; until then they only carry the flag.
- Phase 3 makes no Anthropic API calls.

## Tests and checks

```bash
cd backend
.venv/bin/pytest -q
.venv/bin/ruff check app tests migrations
```

### Real-lecture tests

Two real lecture PDFs are used to check extraction and the full upload-to-ready flow. They are private and never committed. Put `LinearRegression_NQ2k25.pdf` and `ClassificationLR.pdf` in `backend/tests/fixtures/private/` (git-ignored), then run:

```bash
cd backend
.venv/bin/pytest -m real_pdf -v
```

The tests skip themselves if the files are missing.

```bash
cd frontend
npm test
npm run typecheck
npm run lint
npm run build
```

## API docs

With the backend running: http://127.0.0.1:8000/docs (health check at `/api/health`).

## Cost controls

Summary; details in section 10 of the [design doc](docs/superpowers/specs/2026-11-26-lecture-study-design.md):

- Global monthly cap (`APP_MONTHLY_BUDGET_USD`) and per-user cap (`USER_MONTHLY_BUDGET_USD`); AI endpoints return a "budget reached" error when exceeded.
- Per-hour request limits per endpoint.
- Generation cache: the same lecture, operation and parameters are never sent to the API twice.
- Upload and prompt size limits.
- Prepaid Console balance with auto-reload off; separate keys for dev and production.
- A usage page shows tokens and estimated cost.

## Status

Built:

- Health endpoint
- Subjects: create, rename, delete
- App shell with Library and Settings pages
- Migrations, tests, and this dev workflow
- Phase 3: PDF upload and processing (lectures, slide text and images, background jobs, Subject and Lecture pages)

Planned:

- Phase 4: Anthropic integration and usage tracking
- Phase 5: flashcards, cloze cards and quizzes
- Phase 6: SM-2 study sessions and dashboard
- Phase 7: study assistant
- Phase 8: Anki export and refinement
- Phase 9: deployment (login, Postgres, hosting)

# Lecture Study — Design

Status: approved 2026-11-26 (plan, Haiku-only model choice, PDF library, folder).
Pricing source: platform.claude.com/docs/en/about-claude/pricing, fetched 2026-11-26.

## 1. Intent

A website that turns university lecture PDFs into study material — flashcards, cloze cards,
multiple-choice quizzes, summaries — schedules review with SM-2, and answers questions about the
lectures with an assistant grounded in the uploaded slides.

It is a personal side project first. It must be good enough to use every day, and built so it can
later be opened to other students without a rewrite.

## 2. Goals, non-goals, anti-goals

**Goals**
- Accurate, grounded study material. Accuracy over quantity.
- Every generated item keeps its lecture and slide reference.
- The user approves generated cards before they enter study.
- Fast, focused, keyboard-driven study sessions.
- Very low running cost, with hard caps so the API balance cannot be drained.
- Runs locally now; deployable publicly later with small, documented changes.

**Non-goals (for now)**
- PowerPoint input (PDF only; PPTX is a possible later addition).
- Mobile apps, offline mode, collaboration or deck sharing.
- Payments or subscriptions.

**Anti-goals (failure even if it "works")**
- Cards or assistant answers that state things the lecture does not support, or cite the wrong slide.
- Any path where the browser can see the Anthropic API key.
- An LLM call for anything deterministic (scheduling, stats, search ranking, exports).
- Generic AI-SaaS look: purple/indigo gradients, neon, blobs, emoji icons, oversized rounded cards.
- Silently discarding PDF content that could not be extracted.

## 3. Constraints

- **Anthropic only** for language-model work. No OpenAI or other LLM providers.
- **One model: Claude Haiku 5.5 (`claude-haiku-5-5`)**, the cheapest current model
  ($0.10 input / $0.50 output per MTok; cache read $0.01). Set via `ANTHROPIC_MODEL`.
  Haiku prompts over 100K tokens cost 5× more, so every prompt is capped well below that.
- Developed on macOS inside `~/Desktop/vscode/lecture-study`, own git repo.
- Python 3.12 (Homebrew), venv in `backend/.venv`. Node 22.
- PDF libraries must allow keeping the source private if deployed (no AGPL).

## 4. Approaches considered

| Decision | Options | Picked | Why |
|---|---|---|---|
| LLM model | Haiku 5.5 / Sonnet 5.5 / Opus 5.5 | **Haiku 5.5 only** (user's choice) | ~20× cheaper than Sonnet. Quality is controlled through effort, prompts and validation. |
| PDF parsing | PyMuPDF (AGPL) / pypdfium2 + pdfplumber (permissive) | **pypdfium2 + pdfplumber** (user's choice) | Keeps the option of a closed-source public launch. |
| Retrieval | Send whole lecture / keyword only / hybrid keyword + local embeddings | **Hybrid: SQLite FTS5 (BM25) + `fastembed` local embeddings** | Anthropic has no embeddings API; fastembed is ONNX (no PyTorch), runs locally, costs nothing. |
| Classic NLP (spaCy, YAKE, TF-IDF) | Include / drop | **Drop** | With Claude generating, they add heavy dependencies for little value. Layout data gives headings and code; embeddings give near-duplicate detection. |
| Background work | Celery + Redis / DB job table + in-process worker | **DB job table + in-process asyncio worker** | No extra infrastructure; enough for one instance. |
| Auth | Now / later / user-scoped data now, login later | **User-scoped data now, login in Phase 9** | Adding `user_id` later is painful; login screens later are cheap. |
| Database | SQLite / Postgres | **SQLite locally, Postgres-portable** | Simple locally; Alembic migrations; pgvector on deployment. |

## 5. Architecture

```
frontend (React + TS + Vite + Tailwind + Lucide)
   │  JSON over /api, SSE for streamed assistant answers and job progress
backend (FastAPI)
   ├── api/            thin routers, validation, auth dependency
   ├── services/       business logic (decks, cards, study, quiz, assistant, export, usage)
   ├── pdf/            extraction, structure detection, page rendering, image-heavy detection
   ├── ai/             Anthropic client wrapper, prompts, Pydantic output schemas, cost accounting
   ├── retrieval/      chunking, FTS5 index, embeddings, hybrid search
   ├── srs/            SM-2 (pure functions)
   ├── jobs/           job table + worker loop
   ├── models/         SQLAlchemy models
   ├── schemas/        Pydantic API schemas
   └── core/           config, logging, security, rate limiting
SQLite (app.db) + uploads/ directory (PDFs, rendered slide PNGs)
```

In production the backend serves the built frontend from one container.

## 6. Data model (outline)

All user-owned rows carry `user_id`.

- `users` — id, email, password_hash (null for the local user), created_at, monthly_budget_usd.
- `subjects` — grouping for decks (e.g. a module).
- `lectures` — subject, title, original filename, `sha256`, page_count, extraction status,
  extraction warnings, created_at.
- `slides` — lecture, number, text, structured blocks (headings, bullets, code, tables as JSON),
  `needs_vision` flag, vision_text, image path.
- `chunks` — slide-anchored text chunks for retrieval + embedding vector; FTS5 virtual table.
- `decks` — subject, name. Cards may come from several lectures.
- `cards` — deck, lecture, source slide numbers, type (`qa` | `cloze`), front/back or cloze text,
  status (`draft` | `approved` | `rejected`), origin (`ai` | `user`), support flag
  (`supported` | `weak`), SM-2 fields (easiness, repetitions, interval_days, due_at, last_reviewed_at).
- `reviews` — card, rating 0–5, response_ms, reviewed_at, interval before/after.
- `quizzes` / `quiz_questions` / `quiz_attempts` — stem, 4 options, correct index, explanation,
  difficulty, source slides; attempts store chosen option and correctness.
- `conversations` / `messages` — assistant chats with stored citations.
- `generation_cache` — key = hash(lecture sha256 + operation + parameters + prompt version) → result JSON.
- `ai_usage` — per call: user, operation, model, input / output / cache tokens, estimated cost USD,
  latency, status.
- `jobs` — type, status, progress, error, payload, result reference.

## 7. PDF processing

1. Validate the upload: real PDF magic bytes, ≤ 25 MB, ≤ 150 pages, not encrypted. Store under a random filename.
2. Hash the file (sha256). If the user already uploaded identical bytes, reuse that lecture.
3. Per page with pdfplumber: words with font name/size/position →
   - headings (largest/bold text near the top),
   - bullets (leading glyphs, indentation),
   - code (monospace fonts),
   - tables (`extract_tables`).
4. Render each page to PNG with pypdfium2 (thumbnails + vision input).
5. Flag a page `needs_vision` when it has little extractable text or large image coverage.
   The user sees the flag and an estimated cost; flagged pages are sent to Claude vision on request
   (or automatically when under the budget cap) to get text descriptions of diagrams/scans.
6. Nothing is dropped silently: pages with no usable text are listed as extraction warnings.

## 8. AI layer

- One `AnthropicService` wraps the official `anthropic` SDK: timeouts, the SDK's built-in retries,
  typed error handling (rate limit, overload, auth, bad request), and a `refusal` stop-reason check.
  Haiku 5.5 has no server-side fallback, so refusals surface as a clear user message.
- Structured outputs via `client.messages.parse` with Pydantic models for every generation type.
- Thinking stays adaptive (always on for Haiku 5.5); effort is the quality setting:
  `high` for generation, `low` for the assistant. Tune after the Phase 4 quality check.
- Prompt caching on the stable prefix (instructions + lecture text) so cards → quiz → summary on the
  same lecture reuse it.
- Before every call: estimate cost and check the per-user and global budgets. After every call:
  record exact `usage` into `ai_usage`.
- Prompts are versioned constants; the version is part of the generation-cache key.

### Grounding and validation
- The model receives slide text tagged with slide numbers and must cite slide numbers for each item.
- Server-side checks: cited slides exist; key answer terms appear in the cited slide text
  (lexical overlap) — otherwise `support = weak`; near-duplicates (embedding cosine above a threshold)
  against existing cards are dropped; cloze cards hide 1–2 spans and keep the sentence meaningful;
  MCQs have exactly 4 distinct options and one correct index.
- Generated cards start as `draft`. Only `approved` cards enter study.

### Assistant (RAG)
- Hybrid retrieval: BM25 (FTS5) + embedding similarity, merged with reciprocal rank fusion,
  limited to the user's lectures (optionally one subject or lecture). Top ~8 chunks.
- The answer must mark what comes from the lecture (with slide citations) versus general knowledge,
  and say when the material does not cover the question. Citations are validated against the
  retrieved chunks; any that don't match are removed.
- Streamed to the browser over SSE. History trimmed to the last few turns.

## 9. Spaced repetition (SM-2)

Pure, deterministic, no API calls. Ratings 0–5.
- q < 3: repetitions = 0, interval = 1 day.
- q ≥ 3: repetitions 0 → interval 1; 1 → 6; otherwise round(interval × EF); repetitions += 1.
- EF' = EF + (0.1 − (5 − q)(0.08 + (5 − q) × 0.02)), floor 1.3. EF is updated on every rating
  (the original SM-2 formulation).
- next due = review time + interval. The UI previews the next interval for each rating before submit.
- Keyboard: Space reveals, 0–5 rate.
- Quiz answers don't change card scheduling (quizzes are separate items).

## 10. Cost controls

- Monthly global cap (default $5 while personal) — AI endpoints return a clear "budget reached" error.
- Per-user monthly cap (default $0.25) once public, plus per-hour request limits per endpoint.
- Generation cache: identical lecture + operation + parameters is never sent to the API twice.
- Upload limits as above; prompt size capped far below 100K tokens.
- The Console is a prepaid balance with auto-reload off as the final backstop; separate keys for dev
  and production.
- Usage page shows tokens and estimated cost per operation and per month.

Estimated monthly cost with Haiku 5.5: ~$0.06 light / $0.25 moderate / $1.04 heavy per student;
~$14 / $27 / $137 for 50 / 100 / 500 active students. Development and testing: under $2.

## 11. Security

- The API key only exists in `backend/.env` (git-ignored); the frontend never calls Anthropic.
- Upload validation as in §7; files are stored outside any static path and served through
  an authorised endpoint.
- Pydantic validation on all inputs; SQLAlchemy parameterised queries.
- CORS limited to the local frontend origin in development.
- Phase 9: argon2 password hashing, httpOnly SameSite session cookies, CSRF protection,
  login rate limiting, per-user caps, HTTPS-only deployment.

## 12. Frontend

Pages: Dashboard, Library (subjects → lectures → decks, upload), Lecture (slides + extraction
warnings + generate actions), Card review/editor, Study, Quiz, Assistant, Usage, Settings.

Design: warm paper neutrals (#FAF9F6, #F3F2EE), ink text (#18181B), 1px neutral borders, one restrained
accent (forest green), clean sans-serif interface, serif for card content, monospace for code and slide
citations. Dense but readable, small radii, minimal motion, keyboard-first, accessible (WCAG 2.2 AA),
responsive down to phone width. Clear empty, loading and error states.

## 13. Testing

- pytest: SM-2 maths; PDF extraction on generated fixture PDFs and real lectures (multiple slides, empty
  pages, image-only pages, invalid and encrypted files); validation and grounding checks; API routes
  against a temporary SQLite DB; Anki export (open the produced `.apkg` and check its notes); budget caps.
- AI calls are tested with recorded fixtures in unit tests, plus a small opt-in live test suite
  (`pytest -m live`) that spends real (tiny) credits.
- Frontend: `tsc --noEmit`, production build, and main flows checked in a real browser.
- Phase 4 quality check: Haiku 5.5 on 2–3 real lectures, reviewed by hand.

## 14. Phases

1. Planning (done). 2. Foundation. 3. PDF processing. 4. Anthropic integration + quality check.
5. Cards, cloze, quizzes, editing. 6. SM-2, study, dashboard. 7. Assistant. 8. Anki export,
refinement, security review. 9. Deployment preparation (auth, Postgres, hosting).
Each phase ends with tests run, a review, and a commit.

## 15. Left to the builder

- Exact thresholds (needs-vision heuristic, duplicate cosine, lexical support) — tune on real PDFs.
- Embedding model choice within fastembed (start with a small English model).
- Component breakdown and API route naming.
- Hosting provider choice (Phase 9 recommends one).

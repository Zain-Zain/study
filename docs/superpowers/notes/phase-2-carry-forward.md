# Phase 2 carry-forward notes

Decisions and follow-ups that later phase plans must pick up.

## Phase 3 (resolved)
- Transaction boundaries: resolved. One public service call is one transaction; files are written before commit and removed on failure, and deleted only after commit (`app/services/lectures.py`, `app/services/lecture_processing.py`).
- `get_owned` helper: resolved in `app/services/common.py`.
- Sync SQLAlchemy in the asyncio worker: resolved; the worker uses `asyncio.to_thread` (`app/jobs/worker.py`).
- Upload progress: ruled out. The upload shows a spinner only (local uploads are at most 25 MB); processing has a progress bar.
- Bodyless responses: resolved; lecture delete and subject delete return 204.
- Naive datetimes: resolved; `UTCDateTime` rejects naive values (`app/db.py`).

## Phase 4
From the Phase 3 final review.
- Add a "reprocess lecture" path: extraction fixes never reach lectures that are already `ready`.
- Split a job runner from the handler registry to remove the `queue` <-> `lecture_processing` import cycle.
- Add a dedicated test for the IntegrityError/StaleDataError vanish path.
- The stop check runs before the vanish check, and a stop after the last page requeues a finished job.
- Worker tests for notify, loop survival and no warnings.
- Numbered lists ("1. ... 2. ...") merge into one paragraph.
- The local user is seeded with `monthly_budget_usd = 0.25` (the per-user public cap) and never updated. Decide its semantics before enforcing per-user caps (the spec says the $5 global cap governs while personal).
- Strip whitespace from the API key.
- Use Numeric, not Float, for `ai_usage` costs.
- Move `useHealth` out of `services/subjects.ts`.
- Fix the README's cost-controls tense once they exist.

## Phase 7
- Add `apiStream()` for SSE over fetch/ReadableStream (EventSource can't POST).
- Export a shared `toApiError(response)` used by both `apiFetch` and `apiStream`.
- Set `Accept` per helper.

## Phase 8
- Accessibility polish: Esc on the delete confirm and mobile menu, focus return to the menu button, a per-route `document.title` (WCAG 2.4.2), focus after a failed delete, and a favicon.
- Library tests for rename, delete confirm, Esc and the mobile menu.

## Phase 8 (Phase 3 final review)
- The pdfminer logger is muted process-wide.
- `_cluster_levels` chains on the previous x0.
- `empty_pdf` is untested.
- An open bullet is not reset after a table.
- Duplicate `get_subject` helpers; the middleware hand-builds its error JSON.
- No startup sweep of orphan `.part` files in `uploads/tmp`.
- Status changes are not announced (WCAG 4.1.3 Status Messages, an AA gap); progressbars share a name and have no `aria-valuetext`.
- The reused-upload notice isn't announced and persists in history state.
- The disabled Upload button drops focus.
- Breadcrumb flash, NaN ids, tables with no accessible name, new-tab links not announced, images without width/height, stale lecture cache after delete.
- No test that polling stops; the 1 s real-timer test.
- Heading split: a small label above a larger title in the same text box becomes the heading; a heading box with no assigned lines can yield an empty heading block (neither seen in the real PDFs).
- `BULLET_RE` needs whitespace after the glyph, so lines like "•Step 1: …" (LR slide 19) stay in a paragraph with the glyph.
- Bullet levels counted from the heading box shift other levels on LR slide 1 (rank-based `_cluster_levels`).

## Phase 9
- Make startup migrations opt-out (`RUN_MIGRATIONS_ON_STARTUP`) so multiple instances don't race.
- Restrict CORS and `/docs`.
- Gate the dev-only "start uvicorn" hint in `ErrorNotice` on `import.meta.env.DEV`.
- Log the cause in the health 503 path.
- Use `uvicorn --factory` instead of the module-level `app`.
- Add a DB-level guarantee of a single local user, or remove the local user.
- Index `user_id` on slides and jobs.
- Close the middleware test gaps.
- The worker thread can outlive the stop timeout.
- Multi-worker job recovery.
- Per-page CPU/time limits for pathological PDFs.
- Per-user storage quotas.
- Use an `RLock` for `PDFIUM_LOCK` in case a `render_pages` generator is ever left unclosed and collected on a thread holding the lock (all callers close it today).

## Process note
The user's permission settings blocked installing `httpx2`, so the Starlette httpx deprecation warning is filtered in `backend/pytest.ini` instead. Revisit this with the user's approval.

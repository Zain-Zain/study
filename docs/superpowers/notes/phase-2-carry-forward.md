# Phase 2 carry-forward notes

Decisions and follow-ups that later phase plans must pick up.

## Phase 3 (resolved)
- Transaction boundaries: resolved. One public service call is one transaction; files are written before commit and removed on failure, and deleted only after commit (`app/services/lectures.py`, `app/services/lecture_processing.py`).
- `get_owned` helper: resolved in `app/services/common.py`.
- Sync SQLAlchemy in the asyncio worker: resolved; the worker uses `asyncio.to_thread` (`app/jobs/worker.py`).
- Upload progress: ruled out. The upload shows a spinner only (local uploads are at most 25 MB); processing has a progress bar.
- Bodyless responses: resolved; lecture delete and subject delete return 204.
- Naive datetimes: resolved; `UTCDateTime` rejects naive values (`app/db.py`).

## Phase 3 follow-ups
From Phase 3 reviews; the final review will triage them.
- Jobs can be left stranded if an error happens outside `process_lecture`'s main try block.
- `zip(..., strict=False)` in processing hides length mismatches.
- Circular import between `app/jobs/queue.py` and `app/services/lecture_processing.py` (handled by a late import).
- No startup sweep of orphan `.part` files in `uploads/tmp`.
- Status changes are not announced to screen readers on the lecture and subject pages.
- The Subject page shows "1 slides" (no singular).

## Phase 4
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

## Phase 9
- Make startup migrations opt-out (`RUN_MIGRATIONS_ON_STARTUP`) so multiple instances don't race.
- Restrict CORS and `/docs`.
- Gate the dev-only "start uvicorn" hint in `ErrorNotice` on `import.meta.env.DEV`.
- Log the cause in the health 503 path.
- Use `uvicorn --factory` instead of the module-level `app`.
- Add a DB-level guarantee of a single local user, or remove the local user.

## Process note
The user's permission settings blocked installing `httpx2`, so the Starlette httpx deprecation warning is filtered in `backend/pytest.ini` instead. Revisit this with the user's approval.

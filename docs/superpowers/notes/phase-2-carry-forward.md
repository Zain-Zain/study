# Phase 2 carry-forward notes

Decisions and follow-ups that later phase plans must pick up.

## Phase 3
- Transaction boundaries: services currently commit internally. Multi-entity creates (lecture + slides + chunks + job) need one transaction, so decide a convention: services `flush()`, the caller commits.
- Add a shared `get_owned(db, Model, id, user)` helper for nested-resource ownership checks.
- Sync SQLAlchemy inside the asyncio worker must run via `asyncio.to_thread`.
- `fetch` has no upload progress; use XHR if a progress bar is wanted.
- Bodyless responses must be 204.
- Consider rejecting naive datetimes in `UTCDateTime`.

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

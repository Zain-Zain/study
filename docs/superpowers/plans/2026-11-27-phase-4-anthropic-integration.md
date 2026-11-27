# Phase 4 — Anthropic Integration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Connect the backend to the Anthropic API behind hard cost caps, record every call's usage and cost, and use Claude Haiku 5.5 to read the slides that Phase 3 flagged as mostly images. Show the results, the estimate before spending, and a Usage page.

**Architecture:**
- A new `app/ai/` package:
  - `pricing.py`: Decimal prices and estimates;
  - `service.py`: `AnthropicService` over the official SDK;
  - `errors.py`: typed AI errors mapped to API errors;
  - `prompts.py`: versioned prompts and output models.
- New tables `ai_usage` and `generation_cache`; budget, usage and hourly-limit checks in `app/services/usage.py`.
- A `read_slides` background job (the same jobs table and worker as Phase 3) that reads flagged slides one by one through the service. It writes `slides.vision_text` / `vision_description` and caches each answer, so a lecture is never paid for twice.
- A reprocess path that re-runs extraction and restores readings from the cache for free.
- The frontend adds a slide-reading panel on the Lecture page, a real Usage page and AI status in Settings.

**Tech Stack:** As Phase 3, plus `anthropic==2.14.0` (the official SDK, built on `httpx2`).

**Spec:** `docs/superpowers/specs/2026-11-26-lecture-study-design.md`: §3 constraints, §6 data model (`ai_usage`, `generation_cache`, `slides.vision_text`), §7.5 image reading, §8 AI layer, §10 cost controls, §11 security, §12 frontend (Usage page), §13 testing (recorded fixtures, `pytest -m live`, Phase 4 quality check). Follow-ups: `docs/superpowers/notes/phase-2-carry-forward.md`, sections "Phase 4" and "Phase 4 (Phase 3 final review)".

## What the live probe showed (2026-11-27)

The controller made two live calls with the user's key before planning:
- `client.messages.parse(..., output_format=PydanticModel, output_config={"effort": "low"})` with a base64 PNG works on `claude-haiku-5-5`. `parsed_output` is a validated model, the response has a single `text` block, and `stop_reason` is `end_turn`.
- **Real slide 7 of LinearRegression (1280×720 PNG):** 1533 input tokens, 428 output tokens and 0 thinking tokens at effort `low`, in 4.1 s. That is about **$0.00037 per slide**, or about **$0.02 for the 48 flagged slides of both lectures**. The transcription kept the table rows and labels, and the description was factual.
- **Synthetic slide:** the description editorialised ("suggesting … despite the update rule"). The prompt must say to describe only what is visible and not to interpret it.
- A real request and response pair for a synthetic slide (no lecture content) is recorded. The controller places it at `backend/tests/fixtures/anthropic/messages-response.json` and `messages-request.json` before Task 2. Unit tests replay it through an `httpx2.MockTransport`.

## Global Constraints

- **Anthropic only.** The model comes from `settings.anthropic_model`, default `claude-haiku-5-5`, and is never hard-coded in services. The API key is read only from `settings.anthropic_api_key` (`backend/.env`). It is never logged, returned by any endpoint, put in an error message or sent to the frontend. Strip whitespace from the key; a blank key counts as unset.
- **SDK:** `anthropic==2.14.0` and `httpx2==2.16.2`, pinned in `backend/requirements.txt`; both are already installed in the venv.
  - Client: `anthropic.Anthropic(api_key=..., timeout=60.0, max_retries=2)`.
  - Tests inject `http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler))`. If `DefaultHttpxClient` doesn't take `transport`, use `httpx2.Client(transport=...)`, never the `httpx` package.
  - Calls use `client.messages.parse(model=, max_tokens=, system=, messages=, output_format=<PydanticModel>, output_config={"effort": <effort>})`.
  - Never send `temperature`, `top_p`, `top_k`, `budget_tokens`, `thinking: {"type": "enabled"}` or assistant prefill; all of these return 400 on Haiku 5.5. Leave `thinking` unset (adaptive is the default).
- **Prices** (USD per million tokens, as `Decimal`), in `app/ai/pricing.py` as `PRICES = {"claude-haiku-5-5": ModelPrice(input=Decimal("0.10"), output=Decimal("0.50"), cache_write_5m=Decimal("0.125"), cache_write_1h=Decimal("0.20"), cache_read=Decimal("0.01"))}`.
  - Thinking tokens are billed as output and are already included in `output_tokens`.
  - Haiku prompts over 100K tokens cost 5×. Every request is refused before sending if its estimated input exceeds `ai_max_input_tokens = 50_000`.
  - A configured model missing from `PRICES` makes every AI call fail with `ai_not_configured`, because spend could not be accounted for.
- **Estimates:**
  - image tokens = `ceil(width * height / 750)`;
  - text tokens = `ceil(len(text) / 3)`;
  - a request's worst case = estimated input + `max_tokens` output;
  - the user-facing "typical" figure for slide reading = estimated input + 600 output tokens per slide.
- **Costs** are stored as `Numeric(12, 6)` and serialised to the API as strings (Pydantic `Decimal`). Money is never a float in new code.
- **Budgets** (spec §10), with the month = the current UTC calendar month:
  - The global cap is `settings.app_monthly_budget_usd` against the sum of every user's `ai_usage.cost_usd`.
  - The per-user cap is `user.monthly_budget_usd` against that user's sum. It applies only when `user.is_local` is false; while personal, the global cap governs. This settles the Phase 2 carry-forward item.
  - Before every API call: `spent + worst_case_estimate <= cap` for each cap that applies, or else `budget_reached`.
  - After every API response, including refusals and unusable output: record the exact `usage` in `ai_usage`.
  - A failure with no response (a connection error or timeout after the SDK's retries) is recorded with zero tokens and `status="error"`.
- **Hourly limit:** at most `ai_hourly_call_limit = 300` `ai_usage` rows per user in the last 60 minutes, or else `rate_limited`.
- **Generation cache** (spec §8): key = sha256 hex of `json.dumps({"lecture": lecture.sha256, "op": op, "params": params, "prompt": PROMPT_VERSION, "model": model}, sort_keys=True, separators=(",", ":"))`, unique per `(user_id, key)`.
  - A cache hit makes no API call and records no `ai_usage` row.
  - Only successful, validated results are cached.
- **AI error codes** (the error shape is unchanged: `{"error": {"code", "message"}}`):

  | Code | Status | Message |
  |---|---|---|
  | `ai_not_configured` | 503 | "AI features need an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the backend." |
  | `ai_auth_failed` | 503 | "The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in backend/.env." |
  | `budget_reached` | 402 | "This month's AI budget of ${cap} is used up. It resets on the 1st." (cap shown with 2 decimals) |
  | `rate_limited` | 429 | "Too many AI requests in the last hour. Try again later." |
  | `ai_unavailable` | 503 | "Claude is unavailable right now. Try again in a few minutes." |
  | `ai_refused` | 422 | "Claude declined to process this content." |
  | `ai_bad_output` | 502 | "Claude's answer couldn't be used. Try again." |
  | `prompt_too_large` | 422 | "This request is too large to send to Claude." |
  | `lecture_not_ready` | 409 | "This lecture is still being processed." |
  | `job_running` | 409 | "This lecture already has work in progress." |
  | `nothing_to_read` | 409 | "There are no slides left to read." |

- **SDK exception mapping:**
  - `AuthenticationError` and `PermissionDeniedError` → `ai_auth_failed`;
  - `RateLimitError`, `APIConnectionError` (which includes `APITimeoutError`), `InternalServerError` and other `APIStatusError` with status ≥ 500 → `ai_unavailable`;
  - `BadRequestError` → `ai_bad_output`, with the SDK message logged (never returned);
  - `stop_reason == "refusal"` → `ai_refused`;
  - `stop_reason == "max_tokens"`, `parsed_output is None` or a Pydantic `ValidationError` → `ai_bad_output`.
- **Effort:** slide reading uses `"low"`. Phase 5 generation will use `"high"` (spec §8).
- **Testing:**
  - Unit tests never reach the network. Any test that would build a real client without a mock transport fails: the `settings` fixture sets `anthropic_api_key=None` unless a test opts in with a fake key and a mock transport.
  - Live tests carry `@pytest.mark.live`, skip without a key and are **excluded from the default run**: `pytest.ini` gets `addopts = -m "not live"`, and `pytest -m live` runs them.
  - The full live suite must cost under $0.01.
- **Everything from Phase 3 still holds:**
  - user scoping (another user's rows give 404 `not_found`);
  - one service call = one transaction (files and the cache are written before the commit, and files are deleted after it);
  - sync work in the worker runs through `asyncio.to_thread`;
  - the migration naming convention, with explicit multi-column UQ names; the new migration is `0003`, and `test_models_match_migrations` stays green;
  - real lecture PDFs are never committed;
  - no AI co-author trailers in commits;
  - the design rules: paper/ink palette, forest-green accent, lucide icons, no gradients, blobs or emoji, no mock data;
  - unbuilt features say which phase adds them.
- **Never touch** the user's `backend/data/` or their dev servers on ports 8000 and 5173.

## Review Focus

1. **The budget is nearly used up, or a call fails halfway through a reading job.** No call starts that could push spend past a cap. Slides read before the stop keep their text. The job ends `failed` with the budget message. The lecture stays `ready`, and the UI shows the message and can resume later, skipping slides already read. (Task 3 tests.)
2. **The same lecture is read twice, uploaded again or reprocessed.** The second read costs $0: cache hits, no new `ai_usage` rows. Reprocess restores the readings without calling the API. (Task 3 and Task 4 tests.)
3. **The key is missing, invalid, or the API is down or slow.** There's a clear message, no stack trace, nothing stuck in `running`, and the key never appears in logs, responses or errors. (Task 2 and Task 3 tests.)
4. **Claude refuses a slide or returns unusable output.** That slide gets `vision_error`, the job carries on with the next slide, and the tokens spent are still recorded. (Task 3 tests.)
5. **The lecture is deleted, or the backend stops, mid-reading.** There's no crash, no orphan cache or usage rows breaking foreign keys (usage keeps the row with `lecture_id` set to NULL), and a stopped job is re-queued and resumes without re-paying for finished slides. (Task 3 tests.)

---

### Task 1: Usage, cache and pricing foundations

**Files:**
- Create: `backend/app/ai/__init__.py`, `backend/app/ai/pricing.py`
- Create: `backend/app/models/ai_usage.py`, `backend/app/models/generation_cache.py`; register them in `backend/app/models/__init__.py`
- Create: `backend/migrations/versions/0003_ai_usage_cache_vision.py`
- Modify: `backend/app/models/slide.py` (add `vision_description: Text | None` and `vision_error: Text | None`)
- Modify: `backend/app/core/config.py` (strip the key; add `ai_max_input_tokens: int = 50_000`, `ai_hourly_call_limit: int = 300`, `ai_request_timeout_s: float = 60.0`)
- Create: `backend/app/services/usage.py`
- Modify: `backend/requirements.txt` (`anthropic==2.14.0`, `httpx2==2.16.2`); `backend/pytest.ini` (the `live` marker, `addopts = -m "not live"`)
- Test: `backend/tests/test_pricing.py`, `backend/tests/test_usage.py`

**Interfaces:**
- Produces:
  - `pricing.ModelPrice` (a frozen dataclass of Decimals) and `PRICES`.
  - `pricing.price_for(model: str) -> ModelPrice | None`.
  - `pricing.cost_usd(model, *, input_tokens, output_tokens, cache_creation_5m=0, cache_creation_1h=0, cache_read=0) -> Decimal`, quantised to 6 decimals with `ROUND_HALF_UP`.
  - `pricing.image_tokens(width, height) -> int` and `pricing.text_tokens(text) -> int`.
  - `pricing.estimate_usd(model, input_tokens, output_tokens) -> Decimal`.
- Models:
  - `AiUsage` (`ai_usage`): `id`, `user_id` FK CASCADE, `lecture_id` FK **SET NULL** nullable, `operation` String(40), `model` String(64), `input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens` (ints, default 0), `cost_usd` Numeric(12,6), `latency_ms` int, `status` String(16) (`ok` | `refused` | `bad_output` | `error`), `error_code` String(40) nullable, `request_id` String(64) nullable, `created_at` UTCDateTime. Index `ix_ai_usage_user_id_created_at` on `(user_id, created_at)`.
  - `GenerationCache` (`generation_cache`): `id`, `user_id` FK CASCADE, `key` String(64), `operation` String(40), `result` JSON, `created_at`. `UniqueConstraint("user_id", "key", name="uq_generation_cache_user_id_key")`.
- `usage.py`:
  - `month_bounds(now: datetime) -> tuple[datetime, datetime]`;
  - `spent_usd(db, *, since, until, user_id: int | None = None) -> Decimal`;
  - `check_budget(db, settings, user, worst_case_usd: Decimal) -> None`, which raises `BudgetReached(cap: Decimal)`;
  - `check_hourly_limit(db, settings, user) -> None`, which raises `RateLimited`;
  - `record_usage(db, *, user_id, lecture_id, operation, model, usage: dict | None, latency_ms, status, error_code=None, request_id=None) -> AiUsage`, which only flushes. `usage` holds the response's `input_tokens`, `output_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens` and `cache_creation.{ephemeral_5m_input_tokens, ephemeral_1h_input_tokens}`.
  - `BudgetReached` and `RateLimited` live in `app/ai/errors.py`. Create that module here with every AI exception class from the error table: `AiError(code, status, message)` as the base, and the subclasses `AiNotConfigured`, `AiAuthFailed`, `BudgetReached`, `RateLimited`, `AiUnavailable`, `AiRefused`, `AiBadOutput` and `PromptTooLarge`. Their messages are verbatim from the table.
  - Register a FastAPI handler that maps `AiError` to the error shape; extend `register_error_handlers`.
  - `cache_key(*, lecture_sha256, op, params: dict, prompt_version, model) -> str`, `cache_get(db, user_id, key) -> dict | None` and `cache_put(db, *, user_id, key, operation, result: dict) -> None`. `cache_put` flushes and treats an existing key as a no-op (a race-safe `IntegrityError` → rollback to a savepoint).

- [ ] **Step 1: Write failing tests**
  - `test_cost_known_values`: 1533 input + 428 output on `claude-haiku-5-5` → `Decimal("0.000367")`. 1,000,000 cache reads → `Decimal("0.010000")`. 1,000,000 5-minute cache writes → `Decimal("0.125000")`.
  - `test_image_tokens`: 1280×720 → 1229.
  - `test_unknown_model_has_no_price`: `price_for("other") is None`.
  - `test_key_whitespace_stripped`: `Settings(anthropic_api_key="  sk-test \n").anthropic_api_key.get_secret_value() == "sk-test"`; `"   "` → `None`.
  - `test_month_bounds`: `2026-11-27T10:00Z` → `[2026-11-01T00:00Z, 2026-12-01T00:00Z)`; December rolls over to January of the next year.
  - `test_budget_global_cap`:
    - seed rows totalling $4.999 this month plus a $10 row last month;
    - `check_budget(..., worst_case_usd=Decimal("0.002"))` raises `BudgetReached` with cap 5;
    - with `0.001` it passes, because spend may equal the cap but not exceed it.
  - `test_budget_per_user_only_when_not_local`:
    - a non-local user with `monthly_budget_usd=0.25` and $0.25 spent → raises;
    - the local user with the same spend → passes, because only the global cap applies.
  - `test_hourly_limit`: 300 rows in the last hour → `RateLimited`; 300 rows 61 minutes old → passes.
  - `test_record_usage_cost`: the stored `cost_usd` equals `pricing.cost_usd` for the usage dict, and `status` / `error_code` are stored.
  - `test_cache_roundtrip_and_scope`: put then get; another user's get → `None`; a second put of the same key doesn't raise.
  - `test_cache_key_stable`: the same inputs give the same 64-hex key; changing the prompt version changes it.
  - `test_ai_error_handler`: a route raising `BudgetReached(Decimal("5"))` returns 402 `{"error": {"code": "budget_reached", "message": "This month's AI budget of $5.00 is used up. It resets on the 1st."}}`.
  - Deleting a lecture sets `ai_usage.lecture_id` to NULL and keeps the row; deleting a user cascades.
- [ ] **Step 2: Run them and see them fail**, then implement the models, the migration (`0003`, `down_revision="0002"`, which also adds the two slide columns) and the services.
- [ ] **Step 3: Run** `cd backend && .venv/bin/pytest -q && .venv/bin/ruff check app tests migrations`. Expected: all pass, including `test_models_match_migrations`.
  - Now that `httpx2` is installed, check whether Starlette's TestClient still emits the httpx deprecation warning. If it no longer does, remove the filter from `pytest.ini`; if it does, keep the filter and update its comment, because the "httpx2 is not installed" note would be wrong.
- [ ] **Step 4: Commit:** `git add <explicit paths>`, then `git commit -m "feat: AI usage tracking, budgets, generation cache and pricing"`.

### Task 2: AnthropicService

**Files:**
- Create: `backend/app/ai/service.py`, `backend/app/ai/prompts.py`
- Modify: `backend/app/main.py` (build one service per app in the lifespan as `app.state.ai`; it is `None`-safe, raising `AiNotConfigured` at call time when there is no key or the model has no price); `backend/app/deps.py` (`get_ai(request) -> AnthropicService`)
- Copy (controller-provided): `backend/tests/fixtures/anthropic/messages-response.json`, `messages-request.json`
- Create: `backend/tests/anthropic_fake.py` (helpers that build a service whose client uses an `httpx2.MockTransport`, return queued responses and record request bodies)
- Test: `backend/tests/test_ai_service.py`, `backend/tests/test_ai_live.py` (`@pytest.mark.live`)

**Interfaces:**
- Consumes: Task 1's `pricing`, `usage` and `errors`.
- `prompts.py`:
  - `PROMPT_VERSION = "slide-vision-v1"`.
  - `class SlideReading(BaseModel): text: str; description: str`, with field descriptions that say what each holds.
  - `SLIDE_VISION_SYSTEM: str` instructs Claude to:
    - transcribe all readable text exactly, in reading order (code verbatim with line breaks, table rows as `a | b | c` lines, formulas as written);
    - then describe factually what diagrams, plots, tables and screenshots show (axes, labels, trend, what is connected to what);
    - describe only what is visible: no interpretation, no judgement, nothing from outside the slide;
    - if the slide is blank or decorative, say so in one sentence.
  - `slide_vision_messages(png_bytes: bytes, extracted_text: str) -> list[dict]` builds one user turn: the image block (base64 PNG), then a text block giving the already-extracted text (so Claude doesn't need to guess garbled words) and "Read this slide."
- `service.py`, `class AnthropicService`:
  - `__init__(self, settings: Settings, session_factory: sessionmaker, http_client=None)`. The client is built lazily on first use from the stripped key, `timeout=settings.ai_request_timeout_s` and `max_retries=2`.
  - `configured: bool` (a key is present and the model is priced).
  - `parse(self, db: Session, *, user: User, operation: str, lecture_id: int | None, system: str, messages: list[dict], output_format: type[T], max_tokens: int, effort: str, estimated_input_tokens: int) -> T`.
- `parse` runs in this order:
  1. Raise `AiNotConfigured` if not configured.
  2. Raise `PromptTooLarge` if `estimated_input_tokens > settings.ai_max_input_tokens`.
  3. Run `check_hourly_limit`, then `check_budget(worst_case = estimate_usd(model, estimated_input_tokens, max_tokens))`.
  4. Call `messages.parse` and time it.
  5. On a response: record usage with the real tokens, `request_id=response._request_id` and status `ok` / `refused` / `bad_output`. On an SDK exception: record it with zero tokens, status `error` and the mapped code.
  6. **Commit the usage row in its own short session from `session_factory`**, so it survives the caller's rollback. It is the money record.
  7. Raise the mapped `AiError`, or return `parsed_output`.
  - Log only the operation, status, tokens, cost and request id; never the key, the prompt or the image.

- [ ] **Step 1: Write failing tests** (all through the mock transport):
  - `test_parse_success_records_usage`:
    - replay the fixture response;
    - it returns a `SlideReading` with the fixture's text;
    - one `ai_usage` row with 1512/162 tokens, cost `pricing.cost_usd(...)`, status `ok` and a `request_id` (the mock sends a `request-id` header);
    - the outgoing request body has `model`, `output_config.effort == "low"`, an `output_config.format.type == "json_schema"`, and no `temperature`, `top_p`, `top_k` or `thinking` keys.
  - `test_not_configured`: no key → `AiNotConfigured`, no HTTP request and no usage row.
  - `test_unpriced_model`: `anthropic_model="claude-other"` → `AiNotConfigured`.
  - `test_budget_blocks_before_request`: spend seeded at the cap → `BudgetReached`, and the transport is never called.
  - `test_prompt_too_large`: an estimate of 50_001 → `PromptTooLarge`, with no request.
  - `test_refusal`:
    - a response with `stop_reason: "refusal"` and `content: []` → `AiRefused`;
    - a usage row with status `refused` and its tokens recorded.
  - `test_max_tokens_is_bad_output`: `stop_reason: "max_tokens"` with truncated JSON text → `AiBadOutput`, status `bad_output`.
  - `test_invalid_json_is_bad_output`: text `"not json"` → `AiBadOutput`.
  - `test_auth_error`: HTTP 401 with an Anthropic error body → `AiAuthFailed`, and a usage row with status `error` and code `ai_auth_failed`.
  - `test_overloaded`:
    - HTTP 529, `overloaded_error`, with `max_retries=0` in the test → `AiUnavailable`;
    - a connection error raised by the transport → `AiUnavailable`.
  - `test_usage_row_survives_caller_rollback`: call `parse` (success), then `db.rollback()` in the caller; the usage row still exists.
  - `test_key_never_logged`: with a fake key `"sk-ant-test-SECRET"` and `caplog` at DEBUG through a 401, `"SECRET"` is in no log record, exception message or response.
  - `test_health_reports_configured` stays green.
  - **`test_ai_live.py`**, `@pytest.mark.live`, skipped when no key is set: one `parse` call with the synthetic PNG (draw it with Pillow inside the test: a title plus one line) and `effort="low"`, `max_tokens=1000`. Assert:
    - a `SlideReading` comes back and its text contains the title word;
    - the usage row has `input_tokens > 0` and `0 < cost_usd < Decimal("0.002")`.
    - Use a temporary DB, never `backend/data`.
- [ ] **Step 2: Implement and run** `.venv/bin/pytest -q`, which must pass and makes no network calls. Then run `.venv/bin/pytest -m live -v` once (it costs about $0.0003) and paste the output into the report.
- [ ] **Step 3: Commit:** `"feat: AnthropicService with budget checks, usage recording and typed errors"`.

### Task 3: Reading flagged slides (job + API)

**Files:**
- Create: `backend/app/jobs/registry.py` (the `HANDLERS` dict, moved from `queue.py`); move `JobStopped` to `backend/app/jobs/errors.py`, keeping it re-exported from `queue.py` for old imports. This removes the `queue` ↔ `lecture_processing` cycle (a carry-forward item).
- Create: `backend/app/services/slide_reading.py`
- Modify: `backend/app/api/lectures.py`, `backend/app/schemas/lecture.py`, `backend/app/services/lectures.py` (`LectureOut` gains `vision_read_count: int`; the slide schema gains `vision_description` and `vision_error`)
- Test: `backend/tests/test_slide_reading.py`, `backend/tests/test_reading_api.py`

**Interfaces:**
- Consumes: `AnthropicService.parse`; `prompts.SLIDE_VISION_SYSTEM`, `slide_vision_messages`, `SlideReading`, `PROMPT_VERSION`; `usage.cache_*`; `pricing`; the Phase 3 `enqueue_job` and `get_owned`.
- `slide_reading.py`:
  - `VISION_MAX_TOKENS = 4000`, `VISION_EFFORT = "low"` and `TYPICAL_OUTPUT_TOKENS = 600`.
  - `reading_cache_key(lecture, number, model) -> str`, with `op="slide_vision"` and `params={"slide": number}`.
  - `estimate_slide_input_tokens(png_path, extracted_text) -> int`: image tokens from the PNG size, plus `text_tokens(SLIDE_VISION_SYSTEM + extracted_text) + 50`.
  - `reading_state(db, settings, ai, user, lecture) -> ReadingState` (a dataclass), with:
    - `configured`;
    - `flagged` (`needs_vision` count);
    - `read` (slides with `vision_text`);
    - `unread_numbers` (`needs_vision`, no `vision_text`, `has_image`);
    - `estimated_usd` (typical, counting cached slides as $0);
    - `worst_case_usd`;
    - `budget` (`cap`, `spent`, `remaining` for the global cap; when not local, the tighter of the global and user caps);
    - `job` (the latest `read_slides` job for the lecture: `status`, `progress_done`, `progress_total`, `error`; or `None`).
  - `start_reading(db, settings, ai, user, lecture, numbers: list[int] | None) -> Job`, which raises:
    - `lecture_not_ready` if the lecture status isn't `ready`;
    - `job_running` if any queued or running job exists for this lecture;
    - `AiNotConfigured`;
    - 422 `validation_error` with `fields.slides` for unknown numbers, or slides without an image;
    - `nothing_to_read` if the selection is empty after skipping read slides;
    - `BudgetReached` if the worst case for the uncached slides doesn't fit the remaining budget.
    - Otherwise it enqueues `read_slides` with `payload={"slides": numbers}` and `progress_total=len(numbers)`, commits and notifies the worker.
  - `read_slides(db, settings, job, should_stop)` is the job handler, registered as `"read_slides"`. It uses `app.state`'s service through a module-level setter `set_ai_service(service)`, called in the lifespan, because job handlers don't get the request. Tests call the setter with a fake. For each number in order:
    - skip it if it already has `vision_text`;
    - on a cache hit, store it;
    - otherwise call `ai.parse` (operation `"slide_vision"`) and store the result, `cache_put` and clear `vision_error`;
    - commit per slide and advance `progress_done`;
    - honour `should_stop` (`JobStopped`, so the job is requeued) and the lecture vanishing (stop quietly; the cache and usage rows stay valid).
  - Per-slide `AiRefused` / `AiBadOutput`: set `slide.vision_error` to the error message and continue.
  - `AiNotConfigured`, `AiAuthFailed`, `BudgetReached`, `RateLimited`, `AiUnavailable` and `PromptTooLarge`: stop. The job is `failed` with `error` = the error's user message (not `str(exc)` noise). The lecture status is untouched, and slides read so far stay.
  - When finished, the job is `done`.
  - While a `read_slides` job is queued or running, the lecture's `needs_vision` warnings stay as they are; the UI derives "read" from the slides.
- API:
  - `GET /api/lectures/{id}/reading` → `ReadingOut`: `configured`, `flagged`, `read`, `unread`, `estimated_cost_usd: Decimal`, `worst_case_cost_usd: Decimal`, `budget: {cap_usd, spent_usd, remaining_usd}`, `job: {status, progress: Progress, error} | null`.
  - `POST /api/lectures/{id}/reading`, body `{"slides": list[int] | null}` (default null = all unread flagged; at most 150 items) → 202 `ReadingOut`.
  - The Phase 3 lecture detail, list and slides responses gain the new fields.

- [ ] **Step 1: Write failing tests** (fake service via `tests/anthropic_fake.py`; seed lectures with `tests/lecture_seed.py`):
  - `test_reads_unread_flagged_slides`: 3 flagged slides with images, 1 not flagged → after `run_pending_jobs`:
    - the 3 have `vision_text` and `vision_description`;
    - 3 usage rows and 3 cache rows;
    - the job is `done` with progress 3/3.
  - `test_second_read_is_free`:
    - clear `vision_text` on those slides, start again → done, with no new usage rows and the transport not called;
    - `reading_state.estimated_usd == 0`.
  - `test_budget_stops_midway`:
    - budget allows exactly 2 worst-case calls (seed spend accordingly) and 4 flagged slides;
    - the start check is skipped by seeding the spend after `start_reading`;
    - the job is `failed` with the budget message, 2 slides are read and 2 are not, the lecture is still `ready`;
    - a later start reads only the remaining ones.
  - `test_refused_slide_continues`: slide 2 refused → `vision_error == "Claude declined to process this content."`, slides 1 and 3 read, job `done`.
  - `test_auth_failure_fails_job_cleanly`: 401 → job `failed` with the `ai_auth_failed` message, no job left `running`, the lecture `ready`.
  - `test_stop_requeues_and_resumes`: `should_stop` true after the first slide → the job is requeued (attempts −1). The next run reads only the remaining slides and records no usage for slide 1 again.
  - `test_lecture_deleted_midway`: delete the lecture inside the fake's response hook → the job ends without a crash, and the usage rows keep `lecture_id = NULL`.
  - API:
    - `GET reading` numbers and estimate for 24 flagged 1280×720 slides with short text: the estimate is between $0.005 and $0.02;
    - `POST` 202; a second `POST` while queued → 409 `job_running`;
    - `POST` on a processing lecture → 409 `lecture_not_ready`;
    - `POST` with no key → 503 `ai_not_configured`;
    - `POST {"slides":[999]}` → 422 with `fields.slides`;
    - `POST` when all are read → 409 `nothing_to_read`;
    - `POST` when the worst case exceeds the remaining budget → 402 `budget_reached`;
    - another user's lecture → 404;
    - the slide JSON includes `vision_text`, `vision_description` and `vision_error`, and the lecture JSON has `vision_read_count`.
  - `test_registry_has_no_cycle`: `importlib` imports `app.jobs.registry` in a fresh interpreter (`subprocess`) without error, and `app.jobs.queue` has no import of `app.services` at module bottom.
- [ ] **Step 2: Implement; run** the full suite and ruff.
- [ ] **Step 3: Commit:** `"feat: read flagged slides with Claude in a background job"`.

### Task 4: Reprocess, cached readings and Phase 3 follow-ups

**Files:**
- Modify: `backend/app/services/lecture_processing.py` (after creating each slide, restore `vision_text` / `vision_description` from the generation cache when there is a hit, with no API call), `backend/app/services/lectures.py`, `backend/app/api/lectures.py`
- Modify: `backend/app/pdf/extract.py` (numbered list items)
- Test: `backend/tests/test_reprocess.py`, additions to `backend/tests/test_pdf_extract.py`, `backend/tests/test_jobs.py`, `backend/tests/test_worker.py` (new)

**Interfaces:**
- `POST /api/lectures/{id}/reprocess` → 202 `LectureOut` with the status `queued`.
  - It is allowed only when the status is `ready` or `failed` and no job for the lecture is queued or running; otherwise 409 `job_running`.
  - It sets the status to `queued`, clears `error`, enqueues `extract_lecture` and notifies.
  - Re-extraction replaces the slides (the existing delete-then-recreate), so `vision_error` is cleared and readings come back from the cache.
- **Numbered lists:** a line matching `^\s*\d{1,2}[.)]\s+\S` starts a new `bullet` block whose text keeps its number, for example `"1. Load the data"`. Its continuation lines join it under the same rules as glyph bullets.

- [ ] **Step 1: Write failing tests:**
  - `test_reprocess_restores_readings_for_free`:
    - a read lecture (cache rows present), reprocess, run jobs → the status is `ready`;
    - the flagged slides have `vision_text` again;
    - usage row count unchanged, transport not called.
  - `test_reprocess_rejected_while_busy`: 409 while queued, processing or reading.
  - `test_reprocess_other_user_404`.
  - `test_numbered_items_split`: a factory PDF with `"1. Load the data"`, `"2. Fit the model"` and a wrapped continuation → two bullet blocks, the continuation joined to item 1.
  - **Carry-forward:**
    - `test_vanish_integrity_error_path`: the lecture is deleted between slide commits so the next commit raises `IntegrityError`/`StaleDataError` → no crash, the directory is removed, the job isn't left running.
    - `test_stop_checked_before_vanish`: when both happen on the same page, the stop wins and the job requeues.
    - `test_stop_after_last_page_completes`: a stop requested after the last page doesn't requeue a finished job; it ends `done`. Fix the code if needed.
  - `test_worker.py`:
    - `notify()` wakes the loop within 0.2 s, compared with a poll interval of 5 s in the test;
    - a handler raising doesn't kill the loop, so the next job still runs;
    - start/stop emits no `RuntimeWarning` (`pytest -W error::RuntimeWarning`).
- [ ] **Step 2: Implement; run** the suite and `pytest -m real_pdf -v`. The real-PDF assertions stay green; if the numbered-list rule changes a real slide's blocks, report which.
- [ ] **Step 3: Commit:** `"feat: reprocess lectures, restore cached readings, numbered lists"`.

### Task 5: Frontend — slide reading, Usage and Settings

**Files:**
- Create: `frontend/src/services/ai.ts` (`useAiStatus`, `useUsage(month)`, `useReading(lectureId)`, `useStartReading(lectureId)`, `useReprocess(lectureId)`); `frontend/src/services/health.ts` (move `useHealth` there from `services/subjects.ts`, a carry-forward item)
- Create: `frontend/src/components/lectures/ReadingPanel.tsx`; `frontend/src/lib/money.ts` (`formatUsd(value: string): string`, showing "$0.0004" for under a cent with up to 4 significant decimals, otherwise 2 decimals)
- Modify: `frontend/src/pages/LecturePage.tsx`, `frontend/src/components/lectures/SlideList.tsx`, `frontend/src/pages/UsagePage.tsx`, `frontend/src/pages/SettingsPage.tsx`, `frontend/src/types/api.ts`
- Backend (small, in this task): `GET /api/usage?month=YYYY-MM` (default: the current UTC month; invalid → 422) → `UsageOut`, with:
  - `month`;
  - `totals {calls, input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens, cost_usd}`;
  - `by_operation [{operation, calls, input_tokens, output_tokens, cost_usd}]`;
  - `by_day [{date, calls, cost_usd}]`;
  - `budget {app_cap_usd, app_spent_usd, user_cap_usd: Decimal | null, user_spent_usd}`.
  Also `GET /api/ai/status` → `{configured, model, monthly_cap_usd, spent_usd, remaining_usd}`. Both are scoped to the current user (totals) and the global spend (budget). Tests go in `backend/tests/test_usage_api.py`.
- Test: `frontend/src/components/lectures/ReadingPanel.test.tsx`, `frontend/src/pages/UsagePage.test.tsx`, `frontend/src/pages/SettingsPage.test.tsx`, additions to `LecturePage.test.tsx` and `SlideList` tests

**Behaviour:**
- **ReadingPanel** sits on the Lecture page above the slide list and is shown when `flagged > 0` or a job exists. Its states:
  - Not configured: "Reading image slides needs an Anthropic API key. Add ANTHROPIC_API_KEY to backend/.env and restart the backend."
  - Unread > 0 and no active job: "{unread} slides are mostly images. Claude can read them for about {formatUsd(estimated)}." with a primary button "Read {unread} slides". Clicking it opens an inline confirm: "Read {unread} slides for about {estimate}? You have {remaining} of {cap} left this month." with Confirm and Cancel; Esc cancels and focus returns to the button.
  - A job is queued or running: a progress bar ("Reading slide {done} of {total}"); poll `reading` and the slides every 1 s; when it finishes, refresh the slides and the lecture.
  - The job failed: the error in an `ErrorNotice`-style alert, plus the button again if anything is still unread (resume).
  - All read: "All {flagged} image slides have been read by Claude."
  - POST errors are shown inline in the panel (402/409/503 messages from the API).
- **SlideList:**
  - when `vision_text` is set, show a "Read by Claude" section under the extracted blocks: the transcription in a `whitespace-pre-wrap` serif block, and the description in a muted paragraph labelled "What the slide shows";
  - the "Needs image reading" badge becomes "Read by Claude" (neutral) once read;
  - `vision_error` shows as a muted inline warning on that slide.
- **Reprocess:** on the Lecture page, a secondary "Process again" button (shown when the status is `ready` or `failed`) with an inline confirm: "Extract the text and pictures again? Readings by Claude are kept and cost nothing to restore."
- **UsagePage:**
  - previous and next month buttons (next disabled at the current month), with the month in the header;
  - a budget line "Spent {app_spent} of {app_cap} this month" with a meter (`role="meter"` with `aria-valuenow`, `aria-valuemin`, `aria-valuemax` and `aria-valuetext`);
  - totals as a definition list;
  - tables by operation and by day, with captions;
  - empty state: "No AI calls in {Month YYYY}."
  - Operation labels: `slide_vision` → "Slide reading".
- **SettingsPage:** the AI section adds "Monthly budget": "{spent} of {cap} used", and links to the Usage page.
- **Accessibility and design:**
  - keyboard reachable;
  - visible focus;
  - status changes in ReadingPanel announced through a polite live region;
  - no layout overflow at 375 px;
  - the palette and type as before;
  - monospace for token counts and money in tables.

- [ ] **Step 1: Write failing tests:**
  - The backend usage API:
    - totals and grouping over seeded rows in two months;
    - `?month=2026-13` → 422;
    - another user's rows are excluded from the totals, but included in the app budget spend.
  - ReadingPanel: each state above renders its text; confirm → POST then the progress state (mock `fetch` at the `apiFetch` boundary, as existing page tests do); a 402 response shows its message; Esc cancels the confirm and restores focus.
  - SlideList: the read slide shows both sections and the badge text; the `vision_error` text shows.
  - UsagePage: renders totals and rows from a mocked response; the empty state; next-month disabled at the current month.
  - SettingsPage: shows the budget text from `/ai/status`.
  - `formatUsd`: `"0.000367"` → "$0.0004"; `"0.018"` → "$0.018"; `"5.000000"` → "$5.00".
- [ ] **Step 2: Implement; run** `cd frontend && npm test && npm run typecheck && npm run lint && npm run build`, plus the backend suite.
- [ ] **Step 3: Commit:** `"feat: slide reading panel, usage page and AI budget in settings"`.

### Task 6: Live check, quality check and docs

**Files:**
- Create: `backend/tests/test_reading_live.py` (`@pytest.mark.live` and `@pytest.mark.real_pdf`). It reads **two** flagged slides of LinearRegression end to end through the API with a temporary DB. It asserts that both are read, that a second run is free, and that the cost is under $0.002.
- Create: `docs/superpowers/notes/phase-4-quality-check.md`, written by the controller after the live run: per-lecture slide count, cost, latency, and a hand-review summary. It holds counts and short observations only and never quotes the lecture content beyond a few words.
- Modify: `README.md`:
  - "Reading image slides" section: how to start a reading, the estimate, caps, cache, and what reprocess does;
  - the Usage page;
  - Cost controls written in the present tense (a carry-forward item);
  - `pytest -m live` explained, with what it costs;
  - the Status list updated.
- Modify: `docs/superpowers/notes/phase-2-carry-forward.md`: remove the Phase 4 items this phase resolves, and add any Phase 4 follow-ups under their target phase.

- [ ] **Step 1:** Write the live test and run `pytest -m "live and real_pdf" -v` once (it costs under $0.002).
- [ ] **Step 2:** Update the README and the carry-forward notes.
- [ ] **Step 3:** Run every check: the backend suite, `-m real_pdf`, ruff, and the frontend test, typecheck, lint and build.
- [ ] **Step 4: Commit:** `"docs: Phase 4 README, live tests and carry-forward updates"`.

The controller then runs the quality check (both real lectures, all flagged slides, about $0.02, on a scratch backend and DB) and the browser check, and commits the quality-check note.

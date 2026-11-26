# Phase 3 — PDF Processing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upload a lecture PDF into a subject, process it in the background into per-slide structured text and slide images, flag slides that need image reading, and browse the result in the app.

**Architecture:** A pure `app/pdf/` package (validate, extract, render) over pdfplumber and pypdfium2. A `jobs` table with an in-process asyncio worker that runs sync work through `asyncio.to_thread`. Lecture services and API routes on top, and the frontend polls lecture status while processing. Phase 3 makes no Anthropic calls; reading flagged slides with Claude vision arrives in Phase 4. Retrieval chunks, FTS5 and embeddings (the spec's `chunks` table) come with the assistant in Phase 7, which builds them from `slides.text`.

**Tech Stack:** As Phase 2, plus pdfplumber, pypdfium2, Pillow, python-multipart (runtime) and reportlab (dev only, to generate fixture PDFs).

**Spec:** `docs/superpowers/specs/2026-11-26-lecture-study-design.md` (§5 architecture, §6 data model, §7 PDF processing, §11 security, §12 frontend, §13 testing). Phase 2 follow-ups: `docs/superpowers/notes/phase-2-carry-forward.md`.

## What the real lectures showed

These findings come from probing the user's two lectures, `LinearRegression_NQ2k25.pdf` (35 pages, 960×540 pt) and `ClassificationLR.pdf` (60 pages, 720×540 pt). Both were exported from PowerPoint and neither is encrypted. They set the thresholds below:

- **Many slides are pictures.** Code, tables and plots are pasted in as screenshots. About 21 of 35 and 19 of 60 pages have fewer than 60 characters of extractable text (often just a title). No page uses a monospace font.
- **Bullets** are a `•` glyph (ArialMT) at the start of a line. Wrapped continuation lines are indented under the bullet's text.
- **Headings** are the largest text (40–44 pt) near the top.
- **Two-column slides exist.** Classification p.35 has data on the left and an explanation on the right. Plain line extraction interleaves the two columns. pdfminer text boxes, via pdfplumber `laparams={}`, keep them apart.
- **Tables:** `find_tables()` finds a real table only on Classification p.35.
- **Speed:** extracting and rendering both PDFs at 1280 px takes about 2 s per PDF. Full PNGs total about 16 MB for both.

## Global Constraints

- Python interpreter: `/opt/homebrew/bin/python3.12`; virtualenv at `backend/.venv`.
- **New dependencies, pinned exactly:**
  - runtime: `pdfplumber==0.11.11`, `pypdfium2==5.15.2`, `pillow==13.0.0`, `python-multipart==0.0.34`;
  - dev: `reportlab==5.1.2`.
  - Never PyMuPDF/fitz (AGPL).
- **Phase 3 makes zero Anthropic API calls.** No LLM provider other than Anthropic, ever.
- Every user-owned table has a non-null `user_id` foreign key, and every query filters by the current user. Another user's lecture, slide or image returns 404 `not_found`.
- Error responses keep the shape `{"error": {"code", "message", "fields"?}}`. Bodyless responses are 204.
- **Upload limits:**
  - `%PDF-` must appear in the first 1024 bytes;
  - at most `max_upload_bytes = 25 * 1024 * 1024`;
  - at most `max_pdf_pages = 150`;
  - not encrypted;
  - at least 1 page.
- **Error codes:**

  | Code | Status | Message |
  |---|---|---|
  | `not_a_pdf` | 415 | "That file isn't a PDF." |
  | `file_too_large` | 413 | "PDFs can be at most 25 MB." |
  | `too_many_pages` | 422 | "PDFs can have at most 150 pages; this one has {n}." |
  | `encrypted_pdf` | 422 | "This PDF is password-protected. Remove the password and upload it again." |
  | `unreadable_pdf` | 422 | "This PDF couldn't be read. It may be damaged." |
  | `empty_pdf` | 422 | "This PDF has no pages." |

- **Storage:**
  - files live under `settings.uploads_dir / str(user_id) / storage_key /`, where `storage_key = uuid4().hex`;
  - inside that folder: `source.pdf`, `slides/{n:03d}.png` and `slides/{n:03d}-thumb.png`;
  - the original filename is stored in the DB only (basename, at most 255 chars), never used in a path;
  - files are served only through the authorised image endpoint, never a static mount.
- **Image reading:** `needs_vision = char_count < 60 or image_coverage >= 0.40`. `image_coverage` is the sum of the page-clipped image bounding-box areas divided by the page area, capped at 1.0.
- **Rendering:** PNG; the full image has a 1280 px long edge, the thumbnail a 320 px long edge.
- **Transactions** (this settles the Phase 2 carry-forward item):
  - one public service call is one transaction: it commits once at the end, and helpers only `flush()`;
  - files are written before the commit and removed if the commit fails;
  - files are deleted only after a commit succeeds.
- Sync DB and PDF work inside the asyncio worker runs through `asyncio.to_thread`.
- **Real lecture PDFs are never committed.** They live in the git-ignored `backend/tests/fixtures/private/`; tests that use them carry `@pytest.mark.real_pdf` and skip when the files are absent. The controller copies the two PDFs there before Task 1.
- **Migrations:** the new migration is `0002`. Constraints follow the Phase 2 naming convention, and multi-column unique constraints are named explicitly `uq_<table>_<col1>_<col2>`. The existing `test_models_match_migrations` must stay green.
- **Design:**
  - palette, fonts and icon rules as in Phase 2: paper `#FAF9F6`/`#F3F2EE`, ink `#18181B`, forest-green accent, lucide-react icons only;
  - no gradients, blobs or emoji; no mock data;
  - unbuilt features say which phase adds them.
- Commits: no AI co-author trailers.

## Review Focus

1. **The same PDF uploaded twice** (same or different subject) → the existing lecture is reused with no second copy on disk, and the UI says so. If the earlier attempt failed, it is queued again. (Task 4 tests.)
2. **Bad files** → a specific 4xx error shown next to the upload button, with no leftover files and no DB rows. Bad files include a renamed PNG, a zero-byte file, garbage after a `%PDF-` header, an encrypted PDF, one over 25 MB, one over 150 pages, and a filename like `../../x.pdf`. (Task 1 and Task 4 tests.)
3. **Backend stopped mid-processing** → after a restart the lecture finishes, rather than sitting at "processing" forever. After 3 interrupted attempts it fails with a clear message. (Task 3 tests.)
4. **Deleting a lecture or its subject**, even while queued or processing → its files are removed from disk and the worker carries on without crashing. (Task 3 and Task 4 tests.)
5. **Image-only, blank and two-column slides** → never dropped. Each keeps a slide row, is flagged and appears in the warnings, and column text is not interleaved. (Task 1, Task 3 and Task 6 tests.)

---

## File Structure

```
backend/
├── requirements.txt, requirements-dev.txt     + pinned deps above
├── pytest.ini                                 + marker: real_pdf
├── app/
│   ├── core/config.py          + max_upload_bytes, max_pdf_pages, jobs_worker_enabled, jobs_poll_interval_s
│   ├── db.py                   UTCDateTime rejects naive datetimes
│   ├── main.py                 lifespan: recover jobs, start/stop JobWorker
│   ├── pdf/__init__.py, validate.py, extract.py, render.py
│   ├── jobs/__init__.py, queue.py, worker.py
│   ├── models/lecture.py, slide.py, job.py    (+ models/__init__.py)
│   ├── schemas/lecture.py
│   ├── services/common.py      get_owned()
│   ├── services/storage.py     lecture paths, remove_lecture_dir()
│   ├── services/lectures.py    upload, list, get, rename, delete
│   ├── services/lecture_processing.py         process_lecture() job handler
│   ├── services/subjects.py    + get_subject(); delete removes lecture files
│   └── api/lectures.py, api/subjects.py (+ GET one, nested lecture routes), api/router.py
├── migrations/versions/0002_lectures_slides_jobs.py
└── tests/pdf_factory.py, fixtures/private/ (git-ignored),
    test_pdf_validate.py, test_pdf_extract.py, test_pdf_render.py, test_pdf_real.py,
    test_db.py, test_common.py, test_storage.py, test_jobs.py, test_lecture_processing.py,
    test_lectures_api.py, test_real_lectures_e2e.py
frontend/src/
├── types/api.ts                + Lecture, LectureDetail, Slide, Block, Warning
├── services/lectures.ts        hooks
├── components/lectures/UploadButton.tsx, LectureStatus.tsx, SlideBlocks.tsx
├── pages/SubjectPage.tsx (+ .test.tsx), LecturePage.tsx (+ .test.tsx)
├── pages/LibraryPage.tsx       subject names link to the subject page
└── App.tsx                     routes library/subjects/:subjectId, library/lectures/:lectureId
```

---

### Task 1: PDF package — validate, extract, render

**Files:**
- Create: `backend/app/pdf/__init__.py`, `validate.py`, `extract.py`, `render.py`, `backend/tests/pdf_factory.py`
- Modify: `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/pytest.ini` (marker `real_pdf: needs the private lecture PDFs in tests/fixtures/private`), `.gitignore` (`backend/tests/fixtures/private/`)
- Test: `backend/tests/test_pdf_validate.py`, `test_pdf_extract.py`, `test_pdf_render.py`, `test_pdf_real.py`

**Interfaces:**
- Produces:
  - `inspect_pdf(path: Path, max_pages: int) -> int`: returns the page count or raises `AppError` with the codes above (except `file_too_large`, which Task 4 checks while streaming).
  - `@dataclass(frozen=True) PageExtract(text: str, blocks: list[dict], char_count: int, image_coverage: float, needs_vision: bool, error: str | None = None)`.
  - `extract_pages(path: Path) -> Iterator[PageExtract]`: one per page, in order. A page that raises yields `PageExtract("", [], 0, 0.0, True, error=str(exc))` and iteration continues.
  - `needs_vision(char_count: int, image_coverage: float) -> bool`.
  - `render_pages(path: Path, out_dir: Path) -> Iterator[RenderResult]`, where `@dataclass(frozen=True) RenderResult(number: int, ok: bool, error: str | None = None)`. It writes `out_dir/{n:03d}.png` and `out_dir/{n:03d}-thumb.png`, and one failed page doesn't stop the others.
  - `tests/pdf_factory.py`: reportlab builders `make_pdf(path, pages)` plus page builders `text_page(title, bullets)` (a bullet may be `(text, level)`), `wrapped_bullet_page`, `two_column_page(left, right)`, `code_page(lines)` (Courier), `table_page(rows)` (drawn grid), `image_only_page()` (one large raster image), `blank_page()`, `portrait_page()`, and `make_encrypted_pdf(path)` (reportlab `encrypt="secret"`).
  - Block dicts: `{"type": "heading"|"paragraph"|"bullet"|"code"|"table", "text": str, "level": int (bullets only, 0-based), "rows": list[list[str]] (tables only)}`.

**Extraction rules:**
- Open with `pdfplumber.open(path, laparams={})` and walk `page.objects["textboxhorizontal"]` in list order. That is pdfminer's reading order, which keeps columns apart. Take each box's lines and fonts from the page chars inside its bbox.
- Tables come from `page.find_tables()` and become table blocks (`rows` with `None` cells as `""`). Any text box whose centre falls inside a table bbox is skipped, so table text isn't repeated.
- A **heading** is the box with the largest font size whose top is in the top 25% of the page, as long as its size is at least 1.15 × the page's median char size (or it is the only box).
- A **bullet** is a line starting with one of `•◦▪▫‣⁃●○■□–➢➤✓✔-` and then a space. The glyph is stripped. `level` is the rank of the bullet's x0 among the page's distinct bullet x0 values, which are clustered within 6 pt. Following lines in the same box with no glyph that start right of the bullet's x0 are appended to that bullet with a space.
- A **code** block is a box where at least 60% of the chars are in a font whose name contains Mono, Courier, Consolas, Menlo, Code or Inconsolata. Line breaks are kept.
- Other lines in a box join into one **paragraph**.
- `text` is the blocks in order, joined with `\n`:
  - a heading as is;
  - a bullet as `"  " * level + "- " + text`;
  - code as is;
  - table rows as cells joined with `" | "`;
  - a paragraph as is.
- `char_count` counts the non-whitespace chars of the page's extracted words. It excludes the `- `, indent and ` | ` formatting added to `text`, so formatting can't push a slide over the threshold.

- [ ] **Step 1: Write the failing tests**

`test_pdf_validate.py`:
- `test_valid_pdf_returns_page_count`: a 3-page factory PDF gives `3`.
- `test_rejects_non_pdf` (parametrized: PNG bytes, plain text, zero bytes): `AppError` with `status_code == 415` and `code == "not_a_pdf"`.
- `test_rejects_garbage_after_header`: `b"%PDF-1.7\n" + os.urandom(4096)` gives 422 `unreadable_pdf`.
- `test_rejects_encrypted`: 422 `encrypted_pdf`.
- `test_rejects_too_many_pages`: a 3-page PDF with `max_pages=2` gives 422 `too_many_pages`, and `"3"` is in the message.

`test_pdf_extract.py`:
- `test_heading_and_bullet_levels`: the page title "Gradient Descent" plus bullets `("Learning rate controls step size", 0)` and `("Too large diverges", 1)` give:
  - `blocks[0] == {"type": "heading", "text": "Gradient Descent"}`;
  - bullets with those texts (no glyph) and levels 0 and 1.
- `test_wrapped_bullet_is_one_block`: a bullet wrapped onto a second indented line gives one bullet block containing both halves.
- `test_monospace_lines_become_code`: `["import numpy as np", "x = np.zeros(3)"]` gives a code block equal to those lines joined with `\n`.
- `test_table_block_and_no_duplicate_text`: rows `[["Technique", "Purpose"], ["Scaling", "Make features comparable"]]` give a table block with exactly those rows, and "Scaling" appears in no other block.
- `test_two_columns_not_interleaved`: left lines `["Alpha one", "Alpha two"]` and right lines `["Beta one", "Beta two"]` give text in which both Alpha lines come before both Beta lines.
- `test_image_only_page_flagged`: `char_count == 0`, `image_coverage >= 0.4` and `needs_vision`.
- `test_blank_page_flagged`: `char_count == 0`, `image_coverage == 0.0` and `needs_vision`.
- `test_needs_vision_thresholds` (parametrized):

  | char_count | image_coverage | needs_vision |
  |---|---|---|
  | 59 | 0.0 | True |
  | 60 | 0.0 | False |
  | 500 | 0.39 | False |
  | 500 | 0.40 | True |

- `test_slide_text_format`: the text-page `text == "Gradient Descent\n- Learning rate controls step size\n  - Too large diverges"`.

`test_pdf_render.py`:
- `test_renders_full_and_thumb`: two landscape pages and one portrait page give six files. Full images have a long edge of 1280 and thumbnails 320. The portrait full image is 1280 tall.
- `test_render_reports_each_page`: the results are numbered 1..3 and all `ok`.

`test_pdf_real.py`: the module has `pytestmark = pytest.mark.real_pdf` and skips if the files are missing.
- LinearRegression:
  - 35 pages;
  - slide 5's first block is the heading "Linear Regression Scenario";
  - slide 5 has at least 5 bullets, the first being "Context:";
  - one slide-5 bullet starts with "Imagine you work" and contains "particular neighborhood";
  - slides {3, 7, 9, 11, 12, 13, 15, 16, 17, 18, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 34} have `needs_vision`;
  - slides {5, 14, 31, 32} don't.
- Classification:
  - 60 pages;
  - slide 35 has at least one table block;
  - slide 35 has a block starting "For this dataset, the logistic regression has three coefficients", and that block contains neither "X1" nor "2.7810836";
  - slides {11, 12, 13, 14, 15} have `needs_vision`;
  - slides {8, 17, 48, 50} don't.

- [ ] **Step 2: Run them and see them fail.** Run `cd backend && .venv/bin/pip install -r requirements-dev.txt && .venv/bin/pytest tests/test_pdf_validate.py tests/test_pdf_extract.py tests/test_pdf_render.py tests/test_pdf_real.py -v`. Expected: import errors.
- [ ] **Step 3: Implement** `validate.py`, `extract.py` and `render.py` per the interfaces and rules above. `inspect_pdf` uses pypdfium2: catch `PdfiumError`, and map a password error to `encrypted_pdf` and anything else to `unreadable_pdf`. `render_pages` uses `page.render(scale=1280 / max(w, h)).to_pil()`, and the thumbnail is `img.copy()` with `thumbnail((320, 320))`.
- [ ] **Step 4: Run all four files.** Expected: PASS, with no skips because the controller has placed the private PDFs.
- [ ] **Step 5:** `.venv/bin/ruff check app tests migrations`, then commit with `git commit -m "Add PDF validation, structured extraction and page rendering"`.

---

### Task 2: Data model, settings and shared helpers

**Files:**
- Create: `backend/app/models/lecture.py`, `slide.py`, `job.py`, `backend/migrations/versions/0002_lectures_slides_jobs.py`, `backend/app/services/common.py`, `backend/app/services/storage.py`
- Modify: `backend/app/models/__init__.py`, `backend/app/core/config.py`, `backend/app/db.py`, `backend/.env.example` (commented examples of the new settings), `backend/tests/conftest.py` (`settings` fixture sets `jobs_worker_enabled=False`)
- Test: `backend/tests/test_migrations.py` (extend), `test_db.py`, `test_common.py`, `test_storage.py`

**Interfaces:**
- **Settings additions:** `max_upload_bytes: int = 26214400`, `max_pdf_pages: int = 150`, `jobs_worker_enabled: bool = True`, `jobs_poll_interval_s: float = 0.5`.
- **`Lecture`** (`lectures`):
  - columns: id; `user_id` → users CASCADE (index); `subject_id` → subjects CASCADE (index); `title` String(200); `original_filename` String(255); `sha256` String(64); `storage_key` String(32); `size_bytes` int; `page_count` int; `status` String(16), one of `queued|processing|ready|failed`; `error` Text null; `warnings` JSON (default `[]`); `created_at` and `updated_at` as in `Subject`;
  - unique constraint `uq_lectures_user_id_sha256`.
- **`Slide`** (`slides`):
  - columns: id; `user_id` → users CASCADE; `lecture_id` → lectures CASCADE (index); `number` int; `text` Text; `blocks` JSON; `char_count` int; `image_coverage` Float; `needs_vision` bool; `has_image` bool; `vision_text` Text null (filled in Phase 4);
  - unique constraint `uq_slides_lecture_id_number`.
- **`Job`** (`jobs`): id; `user_id` → users CASCADE; `type` String(40); `status` String(16), one of `queued|running|done|failed` (index); `progress_done` int 0; `progress_total` int 0; `error` Text null; `payload` JSON; `lecture_id` → lectures CASCADE, nullable (index); `attempts` int 0; `created_at`; `started_at` null; `finished_at` null.
- **`get_owned(db, model, obj_id: int, user: User, *, message: str) -> T`**: raises `AppError(404, "not_found", message)` when the row is missing or not the user's.
- **`storage.py`:**
  - `lecture_dir(uploads_dir: Path, user_id: int, storage_key: str) -> Path` raises `ValueError` unless `storage_key` matches `^[0-9a-f]{32}$`;
  - `source_path(dir) -> Path`;
  - `slides_dir(dir) -> Path`;
  - `slide_image_path(dir, number: int, size: Literal["full", "thumb"]) -> Path`;
  - `remove_lecture_dir(dir) -> None` (`shutil.rmtree(ignore_errors=True)`);
  - `new_storage_key() -> str`.
- **`UTCDateTime.process_bind_param`** raises `ValueError("naive datetime")` for a naive value.

- [ ] **Step 1: Write the failing tests**
  - `test_db.py::test_naive_datetime_rejected`: flushing a `Subject` with a naive `updated_at` raises (the `StatementError` wraps the `ValueError`).
  - `test_common.py::test_get_owned`:
    - the user's own subject is returned;
    - another user's subject gives 404 with the given message;
    - a missing id gives 404.
  - `test_storage.py`:
    - `test_paths_layout`: `slide_image_path(d, 7, "thumb").name == "007-thumb.png"`;
    - `test_rejects_bad_storage_key`, parametrized over `"../x"`, `"ABC"`, `""` and a 33-char hex string: `ValueError`.
  - `test_migrations.py::test_deleting_subject_cascades_to_lectures_slides_jobs` (tmp DB, raw rows): deleting the subject leaves zero lectures, slides and jobs.
  - `test_migrations.py::test_lecture_sha_unique_per_user`: two lectures with the same sha for one user give `IntegrityError`; the same sha for two users is fine.
- [ ] **Step 2: Run them and see them fail.** Run `.venv/bin/pytest tests/test_db.py tests/test_common.py tests/test_storage.py tests/test_migrations.py -v`.
- [ ] **Step 3: Implement** the models, migration `0002` (`down_revision = "0001"`), settings, helpers and the naive-datetime check.
- [ ] **Step 4: Run the full backend suite.** Expected: PASS, including `test_models_match_migrations`.
- [ ] **Step 5:** run ruff, then commit with `git commit -m "Add lecture, slide and job models with migration 0002"`.

---

### Task 3: Job queue, worker and lecture processing

**Files:**
- Create: `backend/app/jobs/__init__.py`, `queue.py`, `worker.py`, `backend/app/services/lecture_processing.py`
- Modify: `backend/app/main.py` (lifespan)
- Test: `backend/tests/test_jobs.py`, `backend/tests/test_lecture_processing.py`

**Interfaces:**
- Consumes: Task 1 `extract_pages` and `render_pages`; Task 2 models and `storage`.
- Produces:
  - `enqueue_job(db, *, user_id: int, type: str, lecture_id: int | None, payload: dict) -> Job`: flushes only.
  - `claim_next_job(db) -> Job | None`: takes the oldest `queued` job with a conditional `UPDATE … WHERE id = :id AND status = 'queued'` that sets `running`, `started_at` and `attempts + 1`. It commits, and returns `None` when nothing is queued.
  - `recover_interrupted_jobs(db, max_attempts: int = 3) -> int`. Jobs left `running` go back to `queued`, or to `failed` once `attempts >= max_attempts`. A failed job's lecture is set to `failed` with the error "Processing was interrupted too many times. Delete the lecture and upload it again." The function commits.
  - `run_pending_jobs(session_factory, settings, should_stop: Callable[[], bool] = lambda: False) -> int`: claims and runs jobs until none are left or `should_stop()`, using a fresh session per job. It returns the number of jobs run. It never raises for a job failure: it logs the error and marks the job `failed`.
  - `HANDLERS: dict[str, Callable[[Session, Settings, Job, Callable[[], bool]], None]] = {"extract_lecture": process_lecture}`.
  - `class JobStopped(Exception)`: when a handler raises it, the job goes back to `queued` with `attempts - 1`, because a graceful stop isn't an attempt.
  - `class JobWorker(session_factory, settings)` with `start()`, `notify()` and `async stop(timeout: float = 10)`:
    - the loop runs `await asyncio.to_thread(run_pending_jobs, …, should_stop=self._stopping.is_set)`, then waits on the notify event or `jobs_poll_interval_s`;
    - `stop()` sets the stop flag and awaits the task;
    - `self._stopping` is a `threading.Event`.
  - **Lifespan:** call `recover_interrupted_jobs`, then, if `settings.jobs_worker_enabled`, create and start `app.state.job_worker`. Stop it before `engine.dispose()`. `app.state.job_worker` is `None` when disabled.
- `process_lecture(db, settings, job, should_stop) -> None`:
  1. Load the lecture. If it's gone, return.
  2. Set it to `processing`, delete any existing slides for it, set `job.progress_total = lecture.page_count` and `progress_done = 0`, and commit.
  3. For each page, from the zipped `extract_pages` and `render_pages`:
     - add a `Slide`, set `has_image = render.ok` and `job.progress_done = n`, then commit;
     - check `should_stop()` after each page and raise `JobStopped` if it's set;
     - if the lecture has vanished (re-check with `db.get` after each commit), remove its folder and return;
     - a deleted lecture also takes its job and slides with it, so a commit can fail with `IntegrityError` or `StaleDataError`. After any such DB error, roll back and re-check. If the lecture is gone, treat it as vanished rather than as a failure.
  4. Build `warnings`, one per affected slide in slide order:

     | Code | When | Message |
     |---|---|---|
     | `page_error` | extract error | "Slide {n} couldn't be read." |
     | `render_failed` | render failure | "Slide {n}'s picture couldn't be made." |
     | `needs_vision` | flagged slide | "Slide {n} is mostly images, so little text could be read." |

  5. Set `status = "ready"` and `job.status = "done"` with `finished_at`, then commit.
  6. If opening or reading the file fails, set the lecture to `failed` with the error "We couldn't read this PDF. Try uploading it again." and the job to `failed` with the exception text. Log it.

- [ ] **Step 1: Write the failing tests.** They use a helper `seed_lecture(session_factory, settings, pdf_path) -> (lecture_id, job_id)`. It copies the PDF into a new `lecture_dir`, adds a `Lecture` in status `queued` and calls `enqueue_job`.
  - `test_processes_lecture_to_ready`: a 4-page factory PDF (text, image-only, blank, table) gives:
    - lecture `ready`, 4 slides numbered 1..4, job `done` with `progress_done == progress_total == 4`;
    - all 8 PNGs present;
    - `warnings` has the codes `needs_vision` for slides 2 and 3.
  - `test_graceful_stop_requeues_and_resume_does_not_duplicate`: with `should_stop` returning True after the first page, the job is `queued`, `attempts == 0` and `progress_done == 1`. Running again gives `ready` with exactly 4 slides.
  - `test_interrupted_job_recovered`: a job set to `running` with `attempts = 1` gets `recover_interrupted_jobs` returning 1 and status `queued`. Running it gives `ready`.
  - `test_job_fails_after_max_attempts`: `running` with `attempts = 3` ends with the job `failed` and the lecture `failed` with the "interrupted too many times" message.
  - `test_corrupt_source_fails_lecture_but_worker_continues`: two lectures, the first with its `source.pdf` overwritten with garbage, give `run_pending_jobs == 2`. The first is `failed` with the "couldn't read" message, the second `ready`.
  - `test_lecture_deleted_mid_processing`: `should_stop` deletes the lecture in a separate session at page 2 and returns False. Then `run_pending_jobs` returns without raising, no slides remain for that id, and the lecture folder doesn't exist.
  - `test_background_worker_processes_upload`: settings with `jobs_worker_enabled=True` and a `TestClient` context. Seed a lecture, call `app.state.job_worker.notify()`, and poll the DB every 0.1 s for up to 15 s. The lecture becomes `ready`, and the context exits cleanly.
- [ ] **Step 2: Run them and see them fail.** Run `.venv/bin/pytest tests/test_jobs.py tests/test_lecture_processing.py -v`.
- [ ] **Step 3: Implement** the queue, worker, handler and lifespan wiring.
- [ ] **Step 4: Run the full backend suite.** Expected: PASS, and no warnings about un-awaited tasks.
- [ ] **Step 5:** run ruff, then commit with `git commit -m "Add job queue, background worker and lecture processing"`.

---

### Task 4: Lecture API and upload

**Files:**
- Create: `backend/app/schemas/lecture.py`, `backend/app/services/lectures.py`, `backend/app/api/lectures.py`
- Modify: `backend/app/api/subjects.py`, `backend/app/services/subjects.py`, `backend/app/api/router.py`
- Test: `backend/tests/test_lectures_api.py`, `backend/tests/test_subjects.py` (extend)

**Interfaces:**
- Consumes: Tasks 1–3 (`inspect_pdf`, storage, `enqueue_job`, `JobWorker.notify`).
- **Schemas:**
  - `Progress(done: int, total: int)`.
  - `LectureOut`: id, subject_id, title, original_filename, page_count, size_bytes, status, error, `needs_vision_count: int`, `progress: Progress | None` (from the lecture's latest job while queued or processing), created_at, updated_at.
  - `LectureUploadOut(LectureOut)` adds `reused: bool`.
  - `LectureDetailOut(LectureOut)` adds `warnings: list[WarningOut(slide: int | None, code: str, message: str)]`.
  - `SlideOut`: number, text, blocks (`list[BlockOut]`), char_count, image_coverage, needs_vision, has_image, vision_text.
  - `LectureUpdate`: `title`, stripped, 1–200 chars.
- **Routes** (all under `/api`, all owner-scoped):

  | Route | Result |
  |---|---|
  | `GET /subjects/{subject_id}` | `SubjectOut` |
  | `POST /subjects/{subject_id}/lectures` | multipart `file` (required) and optional `title`. **201** `LectureUploadOut(reused=false)` for a new upload, **200** with `reused=true` for an existing one. Calls `notify()` on the worker if it exists. |
  | `GET /subjects/{subject_id}/lectures` | `list[LectureOut]`, newest first |
  | `GET /lectures/{lecture_id}` | `LectureDetailOut` |
  | `PATCH /lectures/{lecture_id}` | `LectureOut` |
  | `DELETE /lectures/{lecture_id}` | 204; removes the folder after commit |
  | `GET /lectures/{lecture_id}/slides` | `list[SlideOut]` by number |
  | `GET /lectures/{lecture_id}/slides/{number}/image?size=thumb\|full` | `FileResponse`, `image/png`, `Cache-Control: private, max-age=3600`. 404 `not_found` if the slide or image is missing; 422 for another `size`. |

- **`create_lecture_from_upload(db, settings, user, subject_id, file: BinaryIO, filename: str, title: str | None) -> tuple[Lecture, bool]`:**
  1. Check `get_owned` on the subject.
  2. If the request's `Content-Length` is over `max_upload_bytes + 1 MiB`, return 413 before reading. The route does this check.
  3. Stream the upload in 1 MiB chunks to `uploads_dir/tmp/{uuid}.part`, hashing with sha256. Past `max_upload_bytes`, delete the part file and raise `file_too_large`.
  4. Call `inspect_pdf` and delete the part file on error.
  5. If a lecture with the same `(user, sha256)` exists:
     - delete the part file;
     - if its status is `failed`, set it to `queued`, clear `error` and enqueue a new job;
     - return `(existing, True)`.
  6. Otherwise, move the file to `lecture_dir/source.pdf` and add the `Lecture` (title = the stripped `title` or the filename stem; `original_filename = PurePath(filename).name[:255]`) and its job, then commit once.
     - On `IntegrityError` from a concurrent duplicate, roll back, remove the folder and return the existing lecture as reused.
- **`delete_subject(db, user, subject_id, uploads_dir)`:** collect the subject's lecture folders, delete the subject, commit, then remove the folders. The route passes `get_app_settings().uploads_dir`.

- [ ] **Step 1: Write the failing tests** (`test_lectures_api.py`, using the `client` fixture and factory PDFs; tests call `run_pending_jobs` to process):
  - `test_upload_then_process`:
    - 201, `status == "queued"`, `reused is False`, title = the filename stem, and `source.pdf` exists under `uploads/<uid>/<key>/`;
    - after `run_pending_jobs`, `GET` shows `ready`, `page_count` and `needs_vision_count`.
  - `test_custom_title_is_trimmed`.
  - `test_duplicate_upload_reuses_lecture`:
    - the same bytes to the same subject and then to another subject both give 200, `reused`, the same id, and an unchanged `subject_id`;
    - exactly one `source.pdf` exists under the uploads folder.
  - `test_reupload_of_failed_lecture_requeues`.
  - `test_upload_errors_leave_nothing_behind` (parametrized):

    | Case | Response |
    |---|---|
    | PNG bytes | 415 `not_a_pdf` |
    | zero bytes | 415 `not_a_pdf` |
    | garbage after header | 422 `unreadable_pdf` |
    | encrypted | 422 `encrypted_pdf` |
    | `max_pdf_pages=2` with a 3-page PDF | 422 `too_many_pages` |
    | `max_upload_bytes=1000` | 413 `file_too_large` |

    After each, there are no lecture rows and no files under `uploads/` except an empty `tmp/`.
  - `test_missing_file_field`: 422 with `"file" in fields`.
  - `test_filename_path_is_ignored`: the filename `"../../evil.pdf"` stores `original_filename == "evil.pdf"` and leaves every file inside `uploads_dir`.
  - `test_unknown_or_foreign_subject_404`.
  - `test_list_lectures_newest_first`.
  - `test_slides_and_images`:
    - slide blocks are returned;
    - `size=thumb` and `size=full` give 200 `image/png` with the cache header;
    - `size=big` gives 422;
    - slide 99 gives 404.
  - `test_foreign_lecture_everything_404`: a second user created in the DB owns a lecture; `GET`, `PATCH`, `DELETE`, slides and image all give 404 for the local user.
  - `test_rename_lecture`: an empty title gives 422.
  - `test_delete_lecture_removes_files`: 204, the folder is gone, and `GET` gives 404.
  - In `test_subjects.py`:
    - `test_get_subject` (200 or 404);
    - `test_delete_subject_removes_lecture_files`.
- [ ] **Step 2: Run them and see them fail.** Run `.venv/bin/pytest tests/test_lectures_api.py tests/test_subjects.py -v`.
- [ ] **Step 3: Implement** the schemas, services and routes.
- [ ] **Step 4: Run the full backend suite and ruff.** Expected: PASS.
- [ ] **Step 5:** commit with `git commit -m "Add lecture upload, listing, slides and image API"`.

---

### Task 5: Frontend — subject page, upload and lecture page

**Files:**
- Create: `frontend/src/services/lectures.ts`, `frontend/src/components/lectures/UploadButton.tsx`, `LectureStatus.tsx`, `SlideBlocks.tsx`, `frontend/src/pages/SubjectPage.tsx`, `SubjectPage.test.tsx`, `LecturePage.tsx`, `LecturePage.test.tsx`
- Modify: `frontend/src/types/api.ts`, `frontend/src/App.tsx`, `frontend/src/pages/LibraryPage.tsx` (+ its test)

**Interfaces:**
- Consumes the Task 4 routes and schemas, mirrored in `types/api.ts` as `Lecture`, `LectureDetail`, `LectureUpload`, `Slide`, `Block`, `LectureWarning` and `Progress`.
- **Hooks:**
  - `useSubject(id)`;
  - `useLectures(subjectId)`, which refetches every 1000 ms while any lecture is `queued` or `processing`;
  - `useLecture(id)`, with the same 1000 ms rule;
  - `useSlides(id, enabled)`;
  - `useUploadLecture(subjectId)`, which sends `FormData` through `apiFetch` (Phase 2 F5 leaves `Content-Type` to the browser);
  - `useRenameLecture()` and `useDeleteLecture()`.
- **Routes:** `library/subjects/:subjectId` → `SubjectPage`, and `library/lectures/:lectureId` → `LecturePage`. Both sit under `/library`, so the sidebar keeps Library highlighted. A breadcrumb reads `Library › {subject} › {lecture}`.
- **`UploadButton`:** a visible button that opens a hidden `<input type="file" accept="application/pdf,.pdf">`.
  - Client-side precheck: a name ending `.pdf` (case-insensitive) or type `application/pdf`, and size ≤ 25 MB. A failure shows "Choose a PDF file." or "PDFs can be at most 25 MB." with `role="alert"`, and no request is sent.
  - While uploading it shows "Uploading…" with the spinner. There's no byte progress bar: local uploads of ≤ 25 MB are quick, and fetch has no upload progress (ruling on the Phase 2 note).
  - Server errors show `error.message` with `role="alert"`.
  - On 201 the list refreshes. On `reused`, it navigates to the lecture with the notice "You'd already uploaded this PDF, so here's the existing lecture."
- **`SubjectPage`:**
  - a header with the subject name and an Upload button;
  - lecture rows: the title as a link, "{page_count} slides", a status chip (`LectureStatus`) and the upload date;
  - the empty state: "No lectures yet. Upload a lecture PDF to get started.";
  - a 404 shows "This subject doesn't exist." with a link back to Library.
- **`LectureStatus`:**
  - `queued` shows "Waiting to start";
  - `processing` shows a `role="progressbar"` with `aria-valuenow={done}`, `aria-valuemax={total}` and the text "Reading slide {done} of {total}";
  - `ready` shows "Ready";
  - `failed` shows "Failed" (danger colour) plus the error text.
- **`LecturePage`:**
  - a title with inline rename (the same pattern as Library), plus Delete with an inline confirm that then navigates to the subject;
  - `LectureStatus`;
  - when ready:
    - a summary line "{n} slides · {k} need image reading";
    - a note: "Slides that need image reading are mostly screenshots or diagrams. Reading them with Claude arrives in Phase 4; until then their text is missing from cards and search.";
    - a "Warnings ({count})" disclosure (`<details>`) listing each warning message;
    - a slide list: each row has a lazy thumbnail `<img src="/api/lectures/{id}/slides/{n}/image?size=thumb" alt="Slide {n}">` linking to the full image in a new tab, the slide number in mono, `SlideBlocks`, and a "Needs image reading" badge when flagged.
- **`SlideBlocks`:**
  - heading → `<h3>`;
  - consecutive bullets → a nested `<ul>` by level;
  - code → `<pre><code>` in mono;
  - table → `<table>` with the first row as a header row;
  - paragraph → `<p>`;
  - an empty slide shows "No text found on this slide."
- **`LibraryPage`:** each subject name becomes a link to `/library/subjects/{id}`. Rename and Delete keep working.

- [ ] **Step 1: Write the failing tests** (Vitest + Testing Library, fetch mocked the same way as the existing tests):
  - `SubjectPage.test.tsx`:
    - `lists lectures with status and slide count`;
    - `shows empty state`;
    - `uploads a PDF as FormData and refreshes`: the request goes to `/api/subjects/1/lectures`, its body is a `FormData` holding `file`, and the list is fetched again;
    - `rejects a non-PDF and a 30 MB file without a request`: `role=alert` text, and fetch is not called for upload;
    - `shows server error message`: a 422 `encrypted_pdf` shows its message;
    - `navigates to existing lecture when reused`: the notice text is visible;
    - `unknown subject shows not-found message`.
  - `LecturePage.test.tsx`:
    - `shows progress while processing`: a progressbar with `aria-valuenow="12"` and the text "Reading slide 12 of 35";
    - `renders slides when ready`: a heading, nested bullet items, `<pre>` code, a table, the thumbnail with alt "Slide 5" and src `/api/lectures/7/slides/5/image?size=thumb`, the badge count and the summary line;
    - `shows failure message`;
    - `lists warnings`;
    - `renames lecture`;
    - `deletes lecture and returns to subject`.
  - `LibraryPage.test.tsx`: `subject name links to subject page`.
- [ ] **Step 2: Run them and see them fail.** Run `cd frontend && npm test`.
- [ ] **Step 3: Implement** using existing `Button`, `EmptyState`, `ErrorNotice` and `Spinner` and the design tokens. Everything is keyboard-reachable with visible focus. Lists use `<ul>`/`<li>`. It stays usable at 375 px, where thumbnails stack above the text.
- [ ] **Step 4: Run** `npm test && npm run typecheck && npm run build`. Expected: PASS.
- [ ] **Step 5:** commit with `git commit -m "Add subject page, PDF upload and lecture page"`.

---

### Task 6: Real-lecture end-to-end check and docs

**Files:**
- Create: `backend/tests/test_real_lectures_e2e.py`
- Modify: `README.md`, `docs/superpowers/notes/phase-2-carry-forward.md`

**Interfaces:** consumes everything above.

- [ ] **Step 1: Write the test** `test_real_lectures_end_to_end` (`real_pdf`; skips if the files are missing). Through the API, create a subject and upload both private PDFs, then run `run_pending_jobs`, timing it. Expect:
  - both `ready` with `page_count` 35 and 60;
  - every slide has `has_image` and both PNG files exist;
  - `needs_vision_count` between 20 and 27 (LinearRegression) and between 19 and 28 (Classification);
  - every `needs_vision` slide appears in `warnings`;
  - processing time under 30 s.
- [ ] **Step 2: Run** `.venv/bin/pytest -m real_pdf -v`, then the full suite. Expected: PASS.
- [ ] **Step 3: Update the README.**
  - Add an "Uploading lectures" section: the limits, where files live (`backend/data/uploads/`), what "needs image reading" means, and that processing runs in the background.
  - Add "Real-lecture tests": put the PDFs in `backend/tests/fixtures/private/` (git-ignored) and run `pytest -m real_pdf`.
- [ ] **Step 4:** in the carry-forward notes, mark the Phase 3 items resolved with a one-line pointer each, and add any new follow-ups.
- [ ] **Step 5:** commit with `git commit -m "Add real-lecture end-to-end test and upload docs"`.

**After Task 6 (controller):** a real-browser check with the two real PDFs:
- upload both, watch the progress, and browse the slides;
- open a flagged slide's full image;
- try a duplicate upload and a non-PDF;
- delete a lecture;
- check at 375 px and with the keyboard only.

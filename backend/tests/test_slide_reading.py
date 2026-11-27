import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, func, select

from app.ai import pricing
from app.core.errors import AppError
from app.db import utcnow
from app.jobs.queue import run_pending_jobs
from app.models import AiUsage, GenerationCache, Job, Lecture
from app.services.slide_reading import (
    reading_state,
    set_ai_service,
    start_reading,
)
from app.services.usage import record_usage
from app.services.users import ensure_local_user
from tests.anthropic_fake import FakeAnthropic, error_body, make_service, variant
from tests.reading_seed import seed_ready_lecture, slide_rows

MODEL = "claude-haiku-5-5"
REFUSED = "Claude declined to process this content."
OK_COST = pricing.cost_usd(MODEL, input_tokens=1512, output_tokens=162)


@pytest.fixture
def keyed(settings):
    return settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})


def setup(factory, keyed, fake, **seed):
    lecture_id = seed_ready_lecture(factory, keyed, **seed)
    service = make_service(keyed, factory, fake)
    set_ai_service(service)
    return lecture_id, service


def start(factory, keyed, service, lecture_id, numbers=None):
    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        lecture = db.get(Lecture, lecture_id)
        return start_reading(db, keyed, service, user, lecture, numbers).id


def job_row(factory, job_id) -> Job:
    with factory() as db:
        return db.get(Job, job_id)


def count(factory, model) -> int:
    with factory() as db:
        return db.scalar(select(func.count()).select_from(model))


def test_reads_unread_flagged_slides(factory, keyed):
    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake)
    job_id = start(factory, keyed, service, lecture_id)

    run_pending_jobs(factory, keyed)

    slides = slide_rows(factory, lecture_id)
    assert [bool(s.vision_text) for s in slides] == [True, True, True, False]
    assert all(s.vision_description for s in slides[:3])
    assert slides[3].vision_description is None
    assert count(factory, AiUsage) == 3
    assert count(factory, GenerationCache) == 3
    job = job_row(factory, job_id)
    assert (job.status, job.progress_done, job.progress_total) == ("done", 3, 3)
    assert job.error is None


def test_second_read_is_free(factory, keyed):
    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake)
    start(factory, keyed, service, lecture_id)
    run_pending_jobs(factory, keyed)
    assert fake.calls == 3
    with factory() as db:
        for slide in slide_rows(factory, lecture_id):
            slide.vision_text = None
            db.merge(slide)
        db.commit()
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        state = reading_state(db, keyed, service, user, db.get(Lecture, lecture_id))
    assert state.estimated_usd == 0
    assert state.worst_case_usd == 0

    job_id = start(factory, keyed, service, lecture_id)
    run_pending_jobs(factory, keyed)

    assert job_row(factory, job_id).status == "done"
    assert fake.calls == 3
    assert count(factory, AiUsage) == 3
    assert all(s.vision_text for s in slide_rows(factory, lecture_id)[:3])


def test_budget_stops_midway(factory, keyed):
    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake, flagged=4, plain=0)
    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        worst = reading_state(db, keyed, service, user, db.get(Lecture, lecture_id)).worst_case_usd / 4
    job_id = start(factory, keyed, service, lecture_id)
    # Seed spend after the start check: room for 2 calls, not a third.
    seeded = Decimal("0.5")
    cap = seeded + worst + OK_COST * Decimal("1.5")
    keyed.app_monthly_budget_usd = float(cap)
    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        record_usage(db, user_id=user.id, lecture_id=None, operation="seed", model=MODEL,
                     usage=None, latency_ms=0, status="ok")
        db.execute(
            AiUsage.__table__.update().values(cost_usd=seeded, created_at=utcnow())
        )
        db.commit()

    run_pending_jobs(factory, keyed)

    job = job_row(factory, job_id)
    assert job.status == "failed"
    assert job.error.startswith("This could cost up to $")
    assert job.error.endswith(f"is left of this month's ${cap:.2f} AI budget.")
    slides = slide_rows(factory, lecture_id)
    assert [bool(s.vision_text) for s in slides] == [True, True, False, False]
    with factory() as db:
        assert db.get(Lecture, lecture_id).status == "ready"

    keyed.app_monthly_budget_usd = 5.0
    start(factory, keyed, service, lecture_id)
    before = fake.calls
    run_pending_jobs(factory, keyed)
    assert fake.calls - before == 2
    assert all(s.vision_text for s in slide_rows(factory, lecture_id))


def test_refused_slide_continues(factory, keyed):
    fake = FakeAnthropic(variant(), variant(stop_reason="refusal", content=[]), variant())
    lecture_id, service = setup(factory, keyed, fake)
    job_id = start(factory, keyed, service, lecture_id)

    run_pending_jobs(factory, keyed)

    s1, s2, s3, _ = slide_rows(factory, lecture_id)
    assert s2.vision_error == REFUSED
    assert s2.vision_text is None
    assert s1.vision_text and s3.vision_text
    assert s1.vision_error is None
    job = job_row(factory, job_id)
    assert (job.status, job.progress_done) == ("done", 3)
    assert count(factory, GenerationCache) == 2


def test_auth_failure_fails_job_cleanly(factory, keyed):
    fake = FakeAnthropic((401, error_body("authentication_error")))
    lecture_id, service = setup(factory, keyed, fake)
    job_id = start(factory, keyed, service, lecture_id)

    run_pending_jobs(factory, keyed)

    job = job_row(factory, job_id)
    assert job.status == "failed"
    assert job.error == "The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in backend/.env."
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Job).where(Job.status == "running")) == 0
        assert db.get(Lecture, lecture_id).status == "ready"
    assert fake.calls == 1


def test_missing_service_fails_job(factory, keyed):
    lecture_id = seed_ready_lecture(factory, keyed)
    service = make_service(keyed, factory, FakeAnthropic())
    job_id = start(factory, keyed, service, lecture_id)
    set_ai_service(None)

    run_pending_jobs(factory, keyed)

    job = job_row(factory, job_id)
    assert job.status == "failed"
    assert job.error.startswith("AI features need an Anthropic API key")


def test_stop_requeues_and_resumes(factory, keyed):
    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake)
    job_id = start(factory, keyed, service, lecture_id)

    run_pending_jobs(factory, keyed, should_stop=lambda: fake.calls >= 1)

    job = job_row(factory, job_id)
    assert (job.status, job.attempts) == ("queued", 0)
    assert [bool(s.vision_text) for s in slide_rows(factory, lecture_id)] == [True, False, False, False]
    assert count(factory, AiUsage) == 1

    run_pending_jobs(factory, keyed)

    assert job_row(factory, job_id).status == "done"
    assert all(s.vision_text for s in slide_rows(factory, lecture_id)[:3])
    assert count(factory, AiUsage) == 3
    assert fake.calls == 3


def test_lecture_deleted_midway(factory, keyed):
    def delete_lecture(_body):
        with factory() as db:
            db.execute(delete(Lecture))
            db.commit()

    fake = FakeAnthropic(hook=delete_lecture)
    lecture_id, service = setup(factory, keyed, fake)
    start(factory, keyed, service, lecture_id)

    assert run_pending_jobs(factory, keyed) == 1

    assert fake.calls == 1
    with factory() as db:
        usage = list(db.scalars(select(AiUsage)))
        assert len(usage) == 1 and usage[0].lecture_id is None
        assert db.scalar(select(func.count()).select_from(Job)) == 0
    assert count(factory, GenerationCache) == 1


def test_registry_has_no_cycle():
    backend = Path(__file__).resolve().parents[1]
    done = subprocess.run(
        [sys.executable, "-c", "import app.jobs.registry as r; assert 'read_slides' in r.HANDLERS"],
        cwd=backend, capture_output=True, text=True, check=False,
    )
    assert done.returncode == 0, done.stderr
    queue_source = (backend / "app" / "jobs" / "queue.py").read_text()
    assert not any(line.startswith("from app.services") for line in queue_source.splitlines())


def test_start_reading_errors(factory, keyed):
    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake)
    with pytest.raises(AppError) as exc:
        start(factory, keyed, service, lecture_id, [999])
    assert exc.value.code == "validation_error" and "slides" in exc.value.fields
    start(factory, keyed, service, lecture_id)
    with pytest.raises(AppError) as exc:
        start(factory, keyed, service, lecture_id)
    assert exc.value.code == "job_running"


def test_estimate_includes_measured_overhead(tmp_path):
    from app.ai import pricing
    from app.ai.prompts import SLIDE_VISION_SYSTEM
    from app.services.slide_reading import (
        PER_SLIDE_OVERHEAD_TOKENS,
        estimate_slide_input_tokens,
    )
    from tests.reading_seed import png_bytes

    assert PER_SLIDE_OVERHEAD_TOKENS == 450
    png = tmp_path / "s.png"
    png.write_bytes(png_bytes(1280, 720))
    assert estimate_slide_input_tokens(png, "abc") == (
        pricing.image_tokens(1280, 720)
        + pricing.text_tokens(SLIDE_VISION_SYSTEM + "abc")
        + 450
    )


def test_start_reading_blocked_by_any_active_job(factory, keyed):
    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake)
    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        db.add(Job(user_id=user.id, type="generate_cards", status="running", lecture_id=lecture_id))
        db.commit()
    with pytest.raises(AppError) as exc:
        start(factory, keyed, service, lecture_id)
    assert exc.value.code == "job_running"

import asyncio
import threading
import time

from fastapi.testclient import TestClient

from app.db import utcnow
from app.jobs.queue import claim_next_job, recover_interrupted_jobs, run_pending_jobs
from app.jobs.worker import JobWorker
from app.main import create_app
from app.models import Job, Lecture
from tests.lecture_seed import four_page_pdf, lecture_state, seed_lecture


def test_interrupted_job_recovered(factory, settings, tmp_path):
    lecture_id, job_id = seed_lecture(
        factory, settings, four_page_pdf(tmp_path / "a.pdf")
    )
    with factory() as db:
        job = db.get(Job, job_id)
        job.status, job.attempts, job.started_at = "running", 1, utcnow()
        db.commit()
    with factory() as db:
        assert recover_interrupted_jobs(db) == 1
    assert lecture_state(factory, lecture_id, job_id)[1].status == "queued"

    run_pending_jobs(factory, settings)
    assert lecture_state(factory, lecture_id, job_id)[0].status == "ready"


def test_job_fails_after_max_attempts(factory, settings, tmp_path):
    lecture_id, job_id = seed_lecture(
        factory, settings, four_page_pdf(tmp_path / "a.pdf")
    )
    with factory() as db:
        job = db.get(Job, job_id)
        job.status, job.attempts = "running", 3
        db.commit()
    with factory() as db:
        assert recover_interrupted_jobs(db) == 1
    lecture, job, _ = lecture_state(factory, lecture_id, job_id)
    assert job.status == "failed"
    assert lecture.status == "failed"
    assert lecture.error == (
        "Processing was interrupted too many times. Delete the lecture and upload it again."
    )


def test_background_worker_processes_upload(settings, tmp_path):
    enabled = settings.model_copy(update={"jobs_worker_enabled": True})
    pdf = four_page_pdf(tmp_path / "a.pdf")
    with TestClient(create_app(enabled)) as client:
        assert client.app.state.job_worker is not None
        session_factory = client.app.state.session_factory
        lecture_id, _ = seed_lecture(session_factory, enabled, pdf)
        client.app.state.job_worker.notify()
        deadline = time.monotonic() + 15
        status = None
        while time.monotonic() < deadline:
            with session_factory() as db:
                status = db.get(Lecture, lecture_id).status
            if status == "ready":
                break
            time.sleep(0.1)
        assert status == "ready"


def test_worker_disabled_leaves_no_worker(client):
    assert client.app.state.job_worker is None


def test_claim_takes_oldest_queued_job_and_counts_attempt(factory, settings, tmp_path):
    pdf = four_page_pdf(tmp_path / "a.pdf")
    _, first = seed_lecture(factory, settings, pdf)
    _, second = seed_lecture(factory, settings, pdf)
    with factory() as db:
        job = claim_next_job(db)
        assert (job.id, job.status, job.attempts) == (first, "running", 1)
        assert job.started_at is not None
        assert claim_next_job(db).id == second
        assert claim_next_job(db) is None


def test_unknown_job_type_is_failed_not_raised(factory, settings, tmp_path):
    _, job_id = seed_lecture(factory, settings, four_page_pdf(tmp_path / "a.pdf"))
    with factory() as db:
        db.get(Job, job_id).type = "mystery"
        db.commit()
    assert run_pending_jobs(factory, settings) == 1
    with factory() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed"
        assert "mystery" in job.error


def test_worker_stops_promptly_and_notify_is_thread_safe(factory, settings):
    slow = settings.model_copy(update={"jobs_poll_interval_s": 60})

    async def scenario() -> float:
        worker = JobWorker(factory, slow)
        worker.start()
        await asyncio.sleep(0.2)
        thread = threading.Thread(target=worker.notify)
        thread.start()
        thread.join()
        started = time.monotonic()
        await worker.stop()
        return time.monotonic() - started

    assert asyncio.run(scenario()) < 2


def _running_reading_job(factory, settings, attempts):
    from tests.reading_seed import seed_ready_lecture

    lecture_id = seed_ready_lecture(factory, settings)
    with factory() as db:
        job = Job(
            user_id=db.get(Lecture, lecture_id).user_id,
            type="read_slides",
            status="running",
            lecture_id=lecture_id,
            payload={"slides": [1, 2, 3]},
            attempts=attempts,
        )
        db.add(job)
        db.commit()
        return lecture_id, job.id


def test_reading_job_past_cap_fails_without_touching_lecture(factory, settings):
    lecture_id, job_id = _running_reading_job(factory, settings, 3)
    with factory() as db:
        assert recover_interrupted_jobs(db) == 1
    with factory() as db:
        lecture, job = db.get(Lecture, lecture_id), db.get(Job, job_id)
        assert (lecture.status, lecture.error) == ("ready", None)
        assert job.status == "failed"
        assert job.error == (
            "Reading was interrupted too many times. "
            "Start it again to read the remaining slides."
        )


def test_reading_job_below_cap_is_requeued(factory, settings):
    lecture_id, job_id = _running_reading_job(factory, settings, 1)
    with factory() as db:
        assert recover_interrupted_jobs(db) == 1
    with factory() as db:
        assert db.get(Job, job_id).status == "queued"
        assert db.get(Lecture, lecture_id).status == "ready"


def test_vanish_integrity_error_path(factory, settings, tmp_path, monkeypatch):
    """The lecture disappears between two slide commits, so the next insert hits the FK."""
    from sqlalchemy import select

    from app.models import Slide
    from app.services import lecture_processing
    from app.services.storage import lecture_dir

    lecture_id, _ = seed_lecture(factory, settings, four_page_pdf(tmp_path / "a.pdf"))
    with factory() as db:
        lecture = db.get(Lecture, lecture_id)
        directory = lecture_dir(settings.uploads_dir, lecture.user_id, lecture.storage_key)
    real_render = lecture_processing.render_pages

    def deleting_render(path, out_dir):
        for number, result in enumerate(real_render(path, out_dir), 1):
            if number == 2:  # gone before slide 2 is committed
                with factory() as other:
                    other.delete(other.get(Lecture, lecture_id))
                    other.commit()
            yield result

    monkeypatch.setattr(lecture_processing, "render_pages", deleting_render)
    assert run_pending_jobs(factory, settings) == 1

    with factory() as db:
        assert db.get(Lecture, lecture_id) is None
        assert db.scalars(select(Slide).where(Slide.lecture_id == lecture_id)).all() == []
        assert db.scalars(select(Job).where(Job.status == "running")).all() == []
    assert not directory.exists()


def test_stop_checked_before_vanish(factory, settings, tmp_path):
    """Stop and delete on the same page: the stop wins, the handler asks to be requeued."""
    import pytest

    from app.jobs.errors import JobStopped
    from app.services.lecture_processing import process_lecture
    from app.services.storage import lecture_dir

    lecture_id, job_id = seed_lecture(factory, settings, four_page_pdf(tmp_path / "a.pdf"))
    with factory() as db:
        lecture = db.get(Lecture, lecture_id)
        directory = lecture_dir(settings.uploads_dir, lecture.user_id, lecture.storage_key)

    def stop_and_delete() -> bool:
        with factory() as other:
            other.delete(other.get(Lecture, lecture_id))
            other.commit()
        return True

    with factory() as db:
        job = db.get(Job, job_id)
        with pytest.raises(JobStopped):
            process_lecture(db, settings, job, stop_and_delete)
    assert directory.exists()  # the vanish branch (which removes it) never ran


def test_stop_after_last_page_completes(factory, settings, tmp_path):
    lecture_id, job_id = seed_lecture(factory, settings, four_page_pdf(tmp_path / "a.pdf"))
    state = {"n": 0}

    def stop_after_last_page() -> bool:
        state["n"] += 1  # 1: pre-claim, 2-5: after pages 1-4
        return state["n"] >= 5

    run_pending_jobs(factory, settings, should_stop=stop_after_last_page)
    lecture, job, count = lecture_state(factory, lecture_id, job_id)
    assert (lecture.status, job.status, count) == ("ready", "done", 4)


def test_generation_job_past_cap_gets_its_own_message(factory, settings):
    lecture_id, job_id = _running_reading_job(factory, settings, 3)
    with factory() as db:
        db.get(Job, job_id).type = "generate_cards"
        db.commit()
    with factory() as db:
        assert recover_interrupted_jobs(db) == 1
    with factory() as db:
        lecture, job = db.get(Lecture, lecture_id), db.get(Job, job_id)
        assert lecture.status == "ready"
        assert job.status == "failed"
        assert job.error == (
            "Generating was interrupted too many times. "
            "Start it again; finished parts are reused at no cost."
        )


def test_ai_client_left_open_when_worker_does_not_stop(settings, monkeypatch):
    async def stuck(self, timeout=10):
        return False

    monkeypatch.setattr(JobWorker, "stop", stuck)
    closed = []
    with TestClient(create_app(settings.model_copy(update={"jobs_worker_enabled": True}))) as c:
        monkeypatch.setattr(c.app.state.ai, "close", lambda: closed.append(1))
    assert closed == []


def test_ai_client_closed_after_worker_stops(settings, monkeypatch):
    closed = []
    with TestClient(create_app(settings.model_copy(update={"jobs_worker_enabled": True}))) as c:
        monkeypatch.setattr(c.app.state.ai, "close", lambda: closed.append(1))
    assert closed == [1]

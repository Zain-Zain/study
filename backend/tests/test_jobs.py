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

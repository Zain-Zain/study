import asyncio
import gc
import time
import warnings

from sqlalchemy import select

from app.jobs import worker as worker_module
from app.jobs.registry import HANDLERS
from app.jobs.worker import JobWorker
from app.models import Job, Lecture
from tests.lecture_seed import four_page_pdf, seed_lecture


def test_notify_wakes_the_loop_quickly(factory, settings, monkeypatch):
    slow = settings.model_copy(update={"jobs_poll_interval_s": 5})
    runs: list[float] = []

    def fake_run(session_factory, cfg, should_stop=lambda: False):
        runs.append(time.monotonic())
        return 0

    monkeypatch.setattr(worker_module, "run_pending_jobs", fake_run)

    async def scenario() -> float:
        worker = JobWorker(factory, slow)
        worker.start()
        await asyncio.sleep(0.3)  # first pass done, loop now waiting on the 5s poll
        assert len(runs) == 1
        sent = time.monotonic()
        worker.notify()
        while len(runs) < 2 and time.monotonic() - sent < 3:
            await asyncio.sleep(0.01)
        await worker.stop()
        assert len(runs) == 2
        return runs[1] - sent

    assert asyncio.run(scenario()) < 0.2


def test_failing_handler_does_not_kill_the_loop(factory, settings, tmp_path, monkeypatch):
    pdf = four_page_pdf(tmp_path / "a.pdf")
    first, first_job = seed_lecture(factory, settings, pdf)
    second, second_job = seed_lecture(factory, settings, pdf)
    real = HANDLERS["extract_lecture"]

    def flaky(db, cfg, job, should_stop):
        if job.id == first_job:
            raise RuntimeError("handler blew up")
        real(db, cfg, job, should_stop)

    monkeypatch.setitem(HANDLERS, "extract_lecture", flaky)

    async def scenario() -> None:
        worker = JobWorker(factory, settings)
        worker.start()
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            with factory() as db:
                if db.get(Lecture, second).status == "ready":
                    break
            await asyncio.sleep(0.05)
        await worker.stop()

    asyncio.run(scenario())
    with factory() as db:
        assert db.get(Job, first_job).status == "failed"
        assert db.get(Lecture, first).status == "failed"
        assert db.get(Lecture, second).status == "ready"
        assert db.get(Job, second_job).status == "done"


def test_a_pass_that_raises_is_survived(factory, settings, monkeypatch):
    fast = settings.model_copy(update={"jobs_poll_interval_s": 0.05})
    calls = {"n": 0}

    def sometimes_raises(session_factory, cfg, should_stop=lambda: False):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("disk went away")
        return 0

    monkeypatch.setattr(worker_module, "run_pending_jobs", sometimes_raises)

    async def scenario() -> None:
        worker = JobWorker(factory, fast)
        worker.start()
        await asyncio.sleep(0.5)
        await worker.stop()

    asyncio.run(scenario())
    assert calls["n"] >= 2


def test_start_and_stop_emit_no_runtime_warning(factory, settings):
    async def scenario() -> None:
        worker = JobWorker(factory, settings)
        worker.start()
        await asyncio.sleep(0.1)
        worker.notify()
        await worker.stop()

    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        asyncio.run(scenario())
        gc.collect()
    with factory() as db:
        assert db.scalars(select(Job)).all() == []


def test_stop_reports_whether_it_finished(factory, settings, monkeypatch):
    import threading

    release = threading.Event()

    def slow(*args, **kwargs):
        release.wait(5)
        return 0

    monkeypatch.setattr("app.jobs.worker.run_pending_jobs", slow)

    async def scenario() -> tuple[bool, bool]:
        worker = JobWorker(factory, settings)
        worker.start()
        await asyncio.sleep(0.1)
        timed_out = await worker.stop(timeout=0.2)
        release.set()
        idle = JobWorker(factory, settings)
        return timed_out, await idle.stop()

    assert asyncio.run(scenario()) == (False, True)

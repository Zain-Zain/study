from pathlib import Path

from sqlalchemy import func, select

from app.jobs.errors import READ_ERROR
from app.jobs.queue import run_pending_jobs
from app.jobs.registry import HANDLERS
from app.models import Lecture, Slide
from app.services import lecture_processing
from app.services.storage import lecture_dir, slides_dir, source_path
from tests.lecture_seed import four_page_pdf, lecture_state, seed_lecture


def test_processes_lecture_to_ready(factory, settings, tmp_path):
    lecture_id, job_id = seed_lecture(
        factory, settings, four_page_pdf(tmp_path / "a.pdf")
    )

    assert run_pending_jobs(factory, settings) == 1

    lecture, job, count = lecture_state(factory, lecture_id, job_id)
    assert lecture.status == "ready"
    assert count == 4
    assert job.status == "done"
    assert job.progress_done == job.progress_total == 4
    with factory() as db:
        numbers = list(db.scalars(select(Slide.number).order_by(Slide.number)))
    assert numbers == [1, 2, 3, 4]
    images = slides_dir(
        lecture_dir(settings.uploads_dir, lecture.user_id, lecture.storage_key)
    )
    assert len(list(images.glob("*.png"))) == 8
    assert [(w["code"], w["slide"]) for w in lecture.warnings] == [
        ("needs_vision", 2),
        ("needs_vision", 3),
    ]
    assert lecture.warnings[0]["message"] == (
        "Slide 2 is mostly images, so little text could be read."
    )


def test_graceful_stop_requeues_and_resume_does_not_duplicate(
    factory, settings, tmp_path
):
    lecture_id, job_id = seed_lecture(
        factory, settings, four_page_pdf(tmp_path / "a.pdf")
    )

    assert (
        run_pending_jobs(factory, settings, should_stop=lambda: True) == 0
    )  # nothing claimed
    # Stop is first consulted by run_pending_jobs, then after page 1 in the handler.
    state = {"n": 0}

    def stop_after_first_page() -> bool:
        state["n"] += 1
        return state["n"] >= 2

    run_pending_jobs(factory, settings, should_stop=stop_after_first_page)
    lecture, job, count = lecture_state(factory, lecture_id, job_id)
    assert job.status == "queued"
    assert job.attempts == 0
    assert job.progress_done == 1
    assert count == 1

    run_pending_jobs(factory, settings)
    lecture, job, count = lecture_state(factory, lecture_id, job_id)
    assert lecture.status == "ready"
    assert count == 4
    assert job.status == "done"


def test_corrupt_source_fails_lecture_but_worker_continues(factory, settings, tmp_path):
    pdf = four_page_pdf(tmp_path / "a.pdf")
    first, first_job = seed_lecture(factory, settings, pdf)
    second, second_job = seed_lecture(factory, settings, pdf)
    with factory() as db:
        lecture = db.get(Lecture, first)
        directory = lecture_dir(
            settings.uploads_dir, lecture.user_id, lecture.storage_key
        )
    source_path(directory).write_bytes(b"this is not a pdf at all")

    assert run_pending_jobs(factory, settings) == 2

    lecture, job, _ = lecture_state(factory, first, first_job)
    assert lecture.status == "failed"
    assert lecture.error == "We couldn't read this PDF. Try uploading it again."
    assert job.status == "failed"
    assert job.error
    assert lecture_state(factory, second, second_job)[0].status == "ready"


def test_lecture_deleted_mid_processing(factory, settings, tmp_path):
    lecture_id, _ = seed_lecture(factory, settings, four_page_pdf(tmp_path / "a.pdf"))
    with factory() as db:
        lecture = db.get(Lecture, lecture_id)
        directory = lecture_dir(
            settings.uploads_dir, lecture.user_id, lecture.storage_key
        )
    state = {"n": 0}

    def delete_at_page_two() -> bool:
        state["n"] += 1
        if state["n"] == 3:  # 1: pre-claim check, 2: after page 1, 3: after page 2
            with factory() as other:
                other.delete(other.get(Lecture, lecture_id))
                other.commit()
        return False

    run_pending_jobs(factory, settings, should_stop=delete_at_page_two)

    with factory() as db:
        assert (
            db.scalar(
                select(func.count())
                .select_from(Slide)
                .where(Slide.lecture_id == lecture_id)
            )
            == 0
        )
        assert db.get(Lecture, lecture_id) is None
    assert not directory.exists()


def test_failure_before_the_loop_still_fails_the_lecture(
    factory, settings, tmp_path, monkeypatch
):
    lecture_id, job_id = seed_lecture(
        factory, settings, four_page_pdf(tmp_path / "a.pdf")
    )

    def boom(self, *args, **kwargs):
        raise OSError("read-only filesystem")

    monkeypatch.setattr(Path, "mkdir", boom)
    run_pending_jobs(factory, settings)

    lecture, job, _ = lecture_state(factory, lecture_id, job_id)
    assert lecture.status == "failed"
    assert lecture.error == READ_ERROR
    assert job.status == "failed"
    assert job.error == "read-only filesystem"


def test_handler_failure_fails_the_lecture_and_names_the_exception(
    factory, settings, tmp_path, monkeypatch
):
    lecture_id, job_id = seed_lecture(
        factory, settings, four_page_pdf(tmp_path / "a.pdf")
    )

    def handler(db, settings, job, should_stop):
        raise RuntimeError()

    monkeypatch.setitem(HANDLERS, "extract_lecture", handler)
    run_pending_jobs(factory, settings)

    lecture, job, _ = lecture_state(factory, lecture_id, job_id)
    assert lecture.status == "failed"
    assert lecture.error == READ_ERROR
    assert job.status == "failed"
    assert job.error == "RuntimeError"


def test_missing_pages_add_a_warning_and_still_reach_ready(
    factory, settings, tmp_path, monkeypatch
):
    lecture_id, job_id = seed_lecture(
        factory, settings, four_page_pdf(tmp_path / "a.pdf")
    )
    real_render = lecture_processing.render_pages

    def short_render(path, out_dir):
        results = list(real_render(path, out_dir))
        yield from results[:-1]

    monkeypatch.setattr(lecture_processing, "render_pages", short_render)
    run_pending_jobs(factory, settings)

    lecture, job, count = lecture_state(factory, lecture_id, job_id)
    assert lecture.status == "ready"
    assert count == 3
    assert job.status == "done"
    assert lecture.warnings[-1] == {
        "slide": None,
        "code": "pages_missing",
        "message": "Only 3 of 4 slides could be read.",
    }

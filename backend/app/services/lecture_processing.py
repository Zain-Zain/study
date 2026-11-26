import logging
from collections.abc import Callable
from contextlib import closing

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db import utcnow
from app.jobs.errors import READ_ERROR, error_text
from app.models import Job, Lecture, Slide
from app.pdf.extract import extract_pages
from app.pdf.render import render_pages
from app.services.storage import (
    lecture_dir,
    remove_lecture_dir,
    slides_dir,
    source_path,
)

logger = logging.getLogger(__name__)


def _exists(db: Session, lecture_id: int) -> bool:
    return db.scalar(select(Lecture.id).where(Lecture.id == lecture_id)) is not None


def _warning(code: str, number: int | None, message: str) -> dict:
    return {"code": code, "slide": number, "message": message}


def process_lecture(
    db: Session, settings: Settings, job: Job, should_stop: Callable[[], bool]
) -> None:
    # Deferred import avoids a cycle with app.jobs.queue.
    from app.jobs.queue import JobStopped

    lecture = db.get(Lecture, job.lecture_id) if job.lecture_id else None
    if lecture is None:
        return
    lecture_id, job_id = lecture.id, job.id
    directory = lecture_dir(settings.uploads_dir, lecture.user_id, lecture.storage_key)
    user_id = lecture.user_id

    warnings: list[dict] = []
    produced = 0
    src = source_path(directory)
    out = slides_dir(directory)
    try:
        lecture.status = "processing"
        lecture.error = None
        db.execute(delete(Slide).where(Slide.lecture_id == lecture_id))
        job.progress_total = lecture.page_count
        job.progress_done = 0
        db.commit()
        out.mkdir(parents=True, exist_ok=True)
        with (
            closing(extract_pages(src)) as pages,
            closing(render_pages(src, out)) as renders,
        ):
            for number, (page, render) in enumerate(
                zip(pages, renders, strict=False), 1
            ):
                db.add(
                    Slide(
                        user_id=user_id,
                        lecture_id=lecture_id,
                        number=number,
                        text=page.text,
                        blocks=page.blocks,
                        char_count=page.char_count,
                        image_coverage=page.image_coverage,
                        needs_vision=page.needs_vision,
                        has_image=render.ok,
                    )
                )
                produced = number
                job.progress_done = number
                db.commit()
                if page.error:
                    warnings.append(
                        _warning(
                            "page_error", number, f"Slide {number} couldn't be read."
                        )
                    )
                elif not render.ok:
                    warnings.append(
                        _warning(
                            "render_failed",
                            number,
                            f"Slide {number}'s picture couldn't be made.",
                        )
                    )
                elif page.needs_vision:
                    warnings.append(
                        _warning(
                            "needs_vision",
                            number,
                            f"Slide {number} is mostly images, so little text could be read.",
                        )
                    )
                if should_stop():
                    raise JobStopped
                if not _exists(db, lecture_id):
                    remove_lecture_dir(directory)
                    return

        total = lecture.page_count
        if produced < total:
            warnings.append(
                _warning(
                    "pages_missing",
                    None,
                    f"Only {produced} of {total} slides could be read.",
                )
            )
        lecture.warnings = warnings
        lecture.status = "ready"
        lecture.error = None
        job.status = "done"
        job.finished_at = utcnow()
        db.commit()
    except JobStopped:
        raise
    except Exception as exc:
        db.rollback()
        if not _exists(db, lecture_id):
            remove_lecture_dir(directory)
            return
        logger.exception("processing lecture %s failed", lecture_id)
        lecture = db.get(Lecture, lecture_id, populate_existing=True)
        job = db.get(Job, job_id, populate_existing=True)
        if lecture is not None:
            lecture.status = "failed"
            lecture.error = READ_ERROR
        if job is not None:
            job.status = "failed"
            job.error = error_text(exc)
            job.finished_at = utcnow()
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise  # run_pending_jobs fails the job and its lecture

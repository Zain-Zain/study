import logging
from collections.abc import Callable

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.db import utcnow
from app.jobs.errors import READ_ERROR, error_text
from app.models import Job, Lecture

logger = logging.getLogger(__name__)

INTERRUPTED_MESSAGE = (
    "Processing was interrupted too many times. Delete the lecture and upload it again."
)


class JobStopped(Exception):
    """Raised by a handler that stopped early because the worker is shutting down."""


def enqueue_job(
    db: Session, *, user_id: int, type: str, lecture_id: int | None, payload: dict
) -> Job:
    job = Job(
        user_id=user_id,
        type=type,
        status="queued",
        lecture_id=lecture_id,
        payload=payload,
    )
    db.add(job)
    db.flush()
    return job


def claim_next_job(db: Session) -> Job | None:
    while True:
        job_id = db.scalar(
            select(Job.id).where(Job.status == "queued").order_by(Job.id).limit(1)
        )
        if job_id is None:
            db.rollback()
            return None
        result = db.execute(
            update(Job)
            .where(Job.id == job_id, Job.status == "queued")
            .values(status="running", started_at=utcnow(), attempts=Job.attempts + 1)
        )
        db.commit()
        if result.rowcount == 1:
            return db.get(Job, job_id, populate_existing=True)


def recover_interrupted_jobs(db: Session, max_attempts: int = 3) -> int:
    jobs = db.scalars(select(Job).where(Job.status == "running")).all()
    for job in jobs:
        if job.attempts >= max_attempts:
            job.status = "failed"
            job.error = INTERRUPTED_MESSAGE
            job.finished_at = utcnow()
            lecture = db.get(Lecture, job.lecture_id) if job.lecture_id else None
            if lecture is not None:
                lecture.status = "failed"
                lecture.error = INTERRUPTED_MESSAGE
        else:
            job.status = "queued"
    db.commit()
    return len(jobs)


def _fail_job(db: Session, job_id: int, error: str) -> None:
    db.rollback()
    job = db.get(Job, job_id, populate_existing=True)
    if job is None:
        return
    job.status = "failed"
    job.error = error
    job.finished_at = utcnow()
    lecture = db.get(Lecture, job.lecture_id) if job.lecture_id else None
    if lecture is not None and lecture.status in ("queued", "processing"):
        lecture.status = "failed"
        lecture.error = READ_ERROR
    db.commit()


def _requeue_job(db: Session, job_id: int) -> None:
    db.rollback()
    job = db.get(Job, job_id, populate_existing=True)
    if job is None:
        return
    job.status = "queued"
    job.attempts = max(job.attempts - 1, 0)
    db.commit()


def run_pending_jobs(
    session_factory: sessionmaker[Session],
    settings: Settings,
    should_stop: Callable[[], bool] = lambda: False,
) -> int:
    ran = 0
    while not should_stop():
        with session_factory() as db:
            job = claim_next_job(db)
            if job is None:
                break
            job_id = job.id
            ran += 1
            handler = HANDLERS.get(job.type)
            try:
                if handler is None:
                    raise ValueError(f"unknown job type {job.type!r}")
                handler(db, settings, job, should_stop)
            except JobStopped:
                _requeue_job(db, job_id)
            except Exception as exc:
                logger.exception("job %s failed", job_id)
                _fail_job(db, job_id, error_text(exc))
    return ran


from app.services.lecture_processing import process_lecture

HANDLERS: dict[str, Callable[[Session, Settings, Job, Callable[[], bool]], None]] = {
    "extract_lecture": process_lecture,
}

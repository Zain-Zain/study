from pathlib import Path

from sqlalchemy import func, select

from app.jobs.queue import enqueue_job
from app.models import Job, Lecture, Slide, Subject
from app.pdf.validate import inspect_pdf
from app.services.storage import lecture_dir, new_storage_key, source_path
from app.services.users import ensure_local_user
from tests.pdf_factory import (
    blank_page,
    image_only_page,
    make_pdf,
    table_page,
    text_page,
)

TABLE = [
    ["Coefficient name", "What the coefficient means"],
    ["Slope", "Change in the target for one unit of the feature"],
    ["Intercept", "Predicted value when every feature is zero"],
]
BULLETS = [
    "Regression models a numeric target from features",
    "Parameters are fit by minimising squared error",
    "Residuals show what the model failed to explain",
]


def four_page_pdf(path: Path) -> Path:
    return make_pdf(
        path,
        [
            text_page("Linear regression basics", BULLETS),
            image_only_page(),
            blank_page(),
            table_page(TABLE),
        ],
    )


def seed_lecture(session_factory, settings, pdf_path: Path) -> tuple[int, int]:
    with session_factory() as db:
        user = ensure_local_user(db, settings.user_monthly_budget_usd)
        subject = db.scalars(select(Subject).where(Subject.user_id == user.id)).first()
        if subject is None:
            subject = Subject(user_id=user.id, name="ML", name_key="ml")
            db.add(subject)
            db.flush()
        key = new_storage_key()
        directory = lecture_dir(settings.uploads_dir, user.id, key)
        directory.mkdir(parents=True)
        source_path(directory).write_bytes(pdf_path.read_bytes())
        lecture = Lecture(
            user_id=user.id,
            subject_id=subject.id,
            title="Lecture",
            original_filename="lecture.pdf",
            sha256=key + key,
            storage_key=key,
            size_bytes=pdf_path.stat().st_size,
            page_count=inspect_pdf(pdf_path, 150),
            status="queued",
        )
        db.add(lecture)
        db.flush()
        job = enqueue_job(
            db,
            user_id=user.id,
            type="extract_lecture",
            lecture_id=lecture.id,
            payload={},
        )
        db.commit()
        return lecture.id, job.id


def lecture_state(session_factory, lecture_id, job_id):
    with session_factory() as db:
        lecture = db.get(Lecture, lecture_id)
        job = db.get(Job, job_id)
        count = db.scalar(
            select(func.count())
            .select_from(Slide)
            .where(Slide.lecture_id == lecture_id)
        )
        return lecture, job, count

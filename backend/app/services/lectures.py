import hashlib
import os
from pathlib import Path, PurePath
from typing import BinaryIO, Literal
from uuid import uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError, file_too_large, job_running
from app.jobs.queue import enqueue_job
from app.models import Job, Lecture, Slide, Subject, User
from app.pdf.validate import inspect_pdf
from app.schemas.lecture import LectureDetailOut, LectureOut, Progress
from app.services import blobstore
from app.services.common import get_owned
from app.services.storage import (
    lecture_dir,
    new_storage_key,
    remove_lecture_dir,
    slide_image_path,
    source_path,
)

CHUNK_BYTES = 1024 * 1024
EXTRACT_JOB = "extract_lecture"
_SUBJECT_NOT_FOUND = "Subject not found."
_LECTURE_NOT_FOUND = "Lecture not found."


def get_subject(db: Session, user: User, subject_id: int) -> Subject:
    return get_owned(db, Subject, subject_id, user, message=_SUBJECT_NOT_FOUND)


def get_lecture(db: Session, user: User, lecture_id: int) -> Lecture:
    return get_owned(db, Lecture, lecture_id, user, message=_LECTURE_NOT_FOUND)


def to_out(db: Session, lectures: list[Lecture]) -> list[LectureOut]:
    """Build LectureOut rows with two grouped queries instead of two per lecture."""
    ids = [lecture.id for lecture in lectures]
    vision = {}
    read: dict[int, int] = {}
    progress: dict[int, Progress] = {}
    if ids:
        vision = {
            lecture_id: count
            for lecture_id, count in db.execute(
                select(Slide.lecture_id, func.count())
                .where(Slide.lecture_id.in_(ids), Slide.needs_vision.is_(True))
                .group_by(Slide.lecture_id)
            )
        }
        read = {
            lecture_id: count
            for lecture_id, count in db.execute(
                select(Slide.lecture_id, func.count())
                .where(Slide.lecture_id.in_(ids), Slide.vision_text.is_not(None))
                .group_by(Slide.lecture_id)
            )
        }
        active = [lec.id for lec in lectures if lec.status in ("queued", "processing")]
        if active:
            latest = (
                select(func.max(Job.id))
                .where(Job.lecture_id.in_(active))
                .group_by(Job.lecture_id)
            )
            for job in db.scalars(select(Job).where(Job.id.in_(latest))):
                progress[job.lecture_id] = Progress(
                    done=job.progress_done, total=job.progress_total
                )
    return [
        _build(
            lecture,
            vision.get(lecture.id, 0),
            read.get(lecture.id, 0),
            progress.get(lecture.id),
        )
        for lecture in lectures
    ]


def _build(
    lecture: Lecture, needs_vision: int, vision_read: int, progress: Progress | None
) -> LectureOut:
    return LectureOut(
        id=lecture.id,
        subject_id=lecture.subject_id,
        title=lecture.title,
        original_filename=lecture.original_filename,
        page_count=lecture.page_count,
        size_bytes=lecture.size_bytes,
        status=lecture.status,
        error=lecture.error,
        needs_vision_count=needs_vision,
        vision_read_count=vision_read,
        progress=progress,
        created_at=lecture.created_at,
        updated_at=lecture.updated_at,
    )


def lecture_out(db: Session, lecture: Lecture) -> LectureOut:
    return to_out(db, [lecture])[0]


def lecture_detail(db: Session, lecture: Lecture) -> LectureDetailOut:
    base = lecture_out(db, lecture)
    return LectureDetailOut(**base.model_dump(), warnings=lecture.warnings or [])


def list_lectures(db: Session, user: User, subject_id: int) -> list[LectureOut]:
    subject = get_subject(db, user, subject_id)
    lectures = list(
        db.scalars(
            select(Lecture)
            .where(Lecture.user_id == user.id, Lecture.subject_id == subject.id)
            .order_by(Lecture.id.desc())
        )
    )
    return to_out(db, lectures)


def rename_lecture(db: Session, user: User, lecture_id: int, title: str) -> LectureOut:
    lecture = get_lecture(db, user, lecture_id)
    lecture.title = title
    db.commit()
    return lecture_out(db, lecture)


def reprocess_lecture(db: Session, user: User, lecture_id: int) -> LectureOut:
    """Extract a lecture again (e.g. after extraction fixes). Cached readings come back free."""
    lecture = get_lecture(db, user, lecture_id)
    busy = db.scalars(
        select(Job.id).where(
            Job.lecture_id == lecture.id, Job.status.in_(("queued", "running"))
        )
    ).first()
    if lecture.status not in ("ready", "failed") or busy is not None:
        raise job_running()
    lecture.status = "queued"
    lecture.error = None
    enqueue_job(db, user_id=user.id, type=EXTRACT_JOB, lecture_id=lecture.id, payload={})
    db.commit()
    return lecture_out(db, lecture)


def delete_lecture(db: Session, settings: Settings, user: User, lecture_id: int) -> None:
    lecture = get_lecture(db, user, lecture_id)
    directory = lecture_dir(settings.uploads_dir, user.id, lecture.storage_key)
    db.delete(lecture)
    db.commit()
    remove_lecture_dir(directory)
    blobstore.delete_dir(settings, directory)


def list_slides(db: Session, user: User, lecture_id: int) -> list[Slide]:
    lecture = get_lecture(db, user, lecture_id)
    return list(
        db.scalars(
            select(Slide)
            .where(Slide.lecture_id == lecture.id, Slide.user_id == user.id)
            .order_by(Slide.number)
        )
    )


def slide_image(
    db: Session,
    settings: Settings,
    user: User,
    lecture_id: int,
    number: int,
    size: Literal["thumb", "full"],
) -> Path:
    lecture = get_lecture(db, user, lecture_id)
    slide = db.scalars(
        select(Slide).where(
            Slide.lecture_id == lecture.id, Slide.user_id == user.id, Slide.number == number
        )
    ).one_or_none()
    missing = AppError(404, "not_found", "Slide image not found.")
    if slide is None or not slide.has_image:
        raise missing
    directory = lecture_dir(settings.uploads_dir, user.id, lecture.storage_key)
    blobstore.pull_dir(settings, directory)
    path = slide_image_path(directory, number, size)
    if not path.is_file():
        raise missing
    return path


def _stream_to_part_file(file: BinaryIO, settings: Settings, part: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with part.open("wb") as out:
        while chunk := file.read(CHUNK_BYTES):
            size += len(chunk)
            if size > settings.max_upload_bytes:
                raise file_too_large(settings.max_upload_bytes)
            digest.update(chunk)
            out.write(chunk)
    return digest.hexdigest(), size


def _existing(db: Session, user: User, sha256: str) -> Lecture | None:
    return db.scalars(
        select(Lecture).where(Lecture.user_id == user.id, Lecture.sha256 == sha256)
    ).one_or_none()


def _reuse(db: Session, user: User, lecture: Lecture) -> tuple[Lecture, bool]:
    if lecture.status == "failed":
        lecture.status = "queued"
        lecture.error = None
        enqueue_job(
            db, user_id=user.id, type=EXTRACT_JOB, lecture_id=lecture.id, payload={}
        )
        db.commit()
    return lecture, True


def create_lecture_from_upload(
    db: Session,
    settings: Settings,
    user: User,
    subject_id: int,
    file: BinaryIO,
    filename: str,
    title: str | None,
) -> tuple[Lecture, bool]:
    subject = get_subject(db, user, subject_id)
    tmp_dir = settings.uploads_dir / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    part = tmp_dir / f"{uuid4().hex}.part"
    directory: Path | None = None
    try:
        sha256, size = _stream_to_part_file(file, settings, part)
        page_count = inspect_pdf(part, settings.max_pdf_pages)

        found = _existing(db, user, sha256)
        if found is not None:
            part.unlink(missing_ok=True)
            return _reuse(db, user, found)

        key = new_storage_key()
        directory = lecture_dir(settings.uploads_dir, user.id, key)
        directory.mkdir(parents=True)
        os.replace(part, source_path(directory))
        blobstore.push_dir(settings, directory)
        original = PurePath(filename).name[:255] or "upload.pdf"
        lecture = Lecture(
            user_id=user.id,
            subject_id=subject.id,
            title=((title or "").strip() or PurePath(original).stem or original)[:200],
            original_filename=original,
            sha256=sha256,
            storage_key=key,
            size_bytes=size,
            page_count=page_count,
            status="queued",
        )
        db.add(lecture)
        db.flush()
        enqueue_job(
            db, user_id=user.id, type=EXTRACT_JOB, lecture_id=lecture.id, payload={}
        )
        db.commit()
        return lecture, False
    except IntegrityError:
        db.rollback()
        if directory is not None:
            remove_lecture_dir(directory)
            blobstore.delete_dir(settings, directory)
        found = _existing(db, user, sha256)
        if found is None:
            raise
        return _reuse(db, user, found)
    except BaseException:
        db.rollback()
        if directory is not None:
            remove_lecture_dir(directory)
            blobstore.delete_dir(settings, directory)
        raise
    finally:
        part.unlink(missing_ok=True)

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.models import Lecture, Subject, User
from app.services import blobstore
from app.services.storage import lecture_dir, remove_lecture_dir


def _not_found() -> AppError:
    return AppError(404, "not_found", "Subject not found.")


def _exists(name: str) -> AppError:
    return AppError(409, "subject_exists", f"You already have a subject called '{name}'.")


def get_subject(db: Session, user: User, subject_id: int) -> Subject:
    subject = db.scalars(
        select(Subject).where(Subject.id == subject_id, Subject.user_id == user.id)
    ).one_or_none()
    if subject is None:
        raise _not_found()
    return subject


def _name_taken(db: Session, user: User, name_key: str, exclude_id: int | None = None) -> bool:
    query = select(Subject.id).where(Subject.user_id == user.id, Subject.name_key == name_key)
    if exclude_id is not None:
        query = query.where(Subject.id != exclude_id)
    return db.scalars(query).first() is not None


def _commit(db: Session, name: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _exists(name) from None


def list_subjects(db: Session, user: User) -> list[Subject]:
    return list(
        db.scalars(select(Subject).where(Subject.user_id == user.id).order_by(Subject.name_key))
    )


def create_subject(db: Session, user: User, name: str) -> Subject:
    name_key = name.casefold()
    if _name_taken(db, user, name_key):
        raise _exists(name)
    subject = Subject(user_id=user.id, name=name, name_key=name_key)
    db.add(subject)
    _commit(db, name)
    return subject


def rename_subject(db: Session, user: User, subject_id: int, name: str) -> Subject:
    subject = get_subject(db, user, subject_id)
    name_key = name.casefold()
    if _name_taken(db, user, name_key, exclude_id=subject.id):
        raise _exists(name)
    subject.name = name
    subject.name_key = name_key
    _commit(db, name)
    return subject


def delete_subject(db: Session, settings: Settings, user: User, subject_id: int) -> None:
    subject = get_subject(db, user, subject_id)
    keys = db.scalars(
        select(Lecture.storage_key).where(
            Lecture.subject_id == subject.id, Lecture.user_id == user.id
        )
    ).all()
    directories = [lecture_dir(settings.uploads_dir, user.id, key) for key in keys]
    db.delete(subject)
    db.commit()
    for directory in directories:
        remove_lecture_dir(directory)
        blobstore.delete_dir(settings, directory)

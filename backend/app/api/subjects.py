from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.deps import get_app_settings, get_current_user, get_db
from app.models import User
from app.schemas.subject import SubjectCreate, SubjectOut, SubjectUpdate
from app.services import subjects as service

router = APIRouter(prefix="/subjects", tags=["subjects"])


@router.get("", response_model=list[SubjectOut])
def list_subjects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):  # noqa: B008
    return service.list_subjects(db, user)


@router.post("", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(
    body: SubjectCreate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.create_subject(db, user, body.name)


@router.get("/{subject_id}", response_model=SubjectOut)
def get_subject(
    subject_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.get_subject(db, user, subject_id)


@router.patch("/{subject_id}", response_model=SubjectOut)
def rename_subject(
    subject_id: int,
    body: SubjectUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.rename_subject(db, user, subject_id, body.name)


@router.delete("/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(
    subject_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    service.delete_subject(db, user, subject_id, settings.uploads_dir)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

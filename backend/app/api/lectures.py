from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.ai.service import AnthropicService
from app.core.config import Settings
from app.deps import get_ai, get_app_settings, get_current_user, get_db
from app.models import User
from app.schemas.lecture import (
    LectureDetailOut,
    LectureOut,
    LectureUpdate,
    LectureUploadOut,
    ReadingOut,
    ReadingStart,
    SlideOut,
)
from app.services import lectures as service
from app.services import slide_reading

router = APIRouter(tags=["lectures"])


@router.post(
    "/subjects/{subject_id}/lectures",
    response_model=LectureUploadOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_lecture(
    subject_id: int,
    request: Request,
    response: Response,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form()] = None,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    lecture, reused = service.create_lecture_from_upload(
        db, settings, user, subject_id, file.file, file.filename or "", title
    )
    worker = request.app.state.job_worker
    if worker is not None:
        worker.notify()
    if reused:
        response.status_code = status.HTTP_200_OK
    out = service.lecture_out(db, lecture)
    return LectureUploadOut(**out.model_dump(), reused=reused)


@router.get("/subjects/{subject_id}/lectures", response_model=list[LectureOut])
def list_lectures(
    subject_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.list_lectures(db, user, subject_id)


@router.get("/lectures/{lecture_id}", response_model=LectureDetailOut)
def get_lecture(
    lecture_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.lecture_detail(db, service.get_lecture(db, user, lecture_id))


@router.patch("/lectures/{lecture_id}", response_model=LectureOut)
def rename_lecture(
    lecture_id: int,
    body: LectureUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.rename_lecture(db, user, lecture_id, body.title)


@router.post(
    "/lectures/{lecture_id}/reprocess",
    response_model=LectureOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def reprocess_lecture(
    lecture_id: int,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    out = service.reprocess_lecture(db, user, lecture_id)
    worker = request.app.state.job_worker
    if worker is not None:
        worker.notify()
    return out


@router.delete("/lectures/{lecture_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lecture(
    lecture_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    service.delete_lecture(db, settings, user, lecture_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/lectures/{lecture_id}/slides", response_model=list[SlideOut])
def list_slides(
    lecture_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.list_slides(db, user, lecture_id)


@router.get("/lectures/{lecture_id}/slides/{number}/image")
def slide_image(
    lecture_id: int,
    number: int,
    size: Literal["thumb", "full"] = "full",
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    path = service.slide_image(db, settings, user, lecture_id, number, size)
    return FileResponse(
        path, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"}
    )


@router.get("/lectures/{lecture_id}/reading", response_model=ReadingOut)
def get_reading(
    lecture_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    ai: AnthropicService = Depends(get_ai),  # noqa: B008
):
    lecture = service.get_lecture(db, user, lecture_id)
    return slide_reading.reading_out(
        slide_reading.reading_state(db, settings, ai, user, lecture)
    )


@router.post(
    "/lectures/{lecture_id}/reading",
    response_model=ReadingOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def start_reading(
    lecture_id: int,
    request: Request,
    body: ReadingStart | None = None,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    ai: AnthropicService = Depends(get_ai),  # noqa: B008
):
    lecture = service.get_lecture(db, user, lecture_id)
    slide_reading.start_reading(
        db, settings, ai, user, lecture, body.slides if body else None
    )
    worker = request.app.state.job_worker
    if worker is not None:
        worker.notify()
    return slide_reading.reading_out(
        slide_reading.reading_state(db, settings, ai, user, lecture)
    )

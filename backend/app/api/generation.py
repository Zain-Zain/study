from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.ai.service import AnthropicService
from app.core.config import Settings
from app.core.errors import AppError
from app.deps import get_ai, get_app_settings, get_current_user, get_db
from app.models import User
from app.schemas.generation import (
    CardKinds,
    CardsStart,
    GenerationEstimateOut,
    QuizStart,
    SummaryOut,
    SummaryStart,
)
from app.services import generation as service
from app.services import lectures as lecture_service

router = APIRouter(tags=["generation"])


CARD_COUNTS = (10, 20, 40)
QUIZ_COUNTS = (5, 10, 20)


def _count(value: int, allowed: tuple[int, ...]) -> int:
    # A Literal[int] query parameter would reject "10", so the check is done by hand.
    if value not in allowed:
        raise AppError(
            422,
            "validation_error",
            "Request validation failed",
            fields={"count": "Input should be " + ", ".join(str(a) for a in allowed)},
        )
    return value


def _notify(request: Request) -> None:
    worker = request.app.state.job_worker
    if worker is not None:
        worker.notify()


@router.get("/lectures/{lecture_id}/generate/cards", response_model=GenerationEstimateOut)
def cards_estimate(
    lecture_id: int,
    count: int = 20,
    kinds: CardKinds = "mixed",
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    count = _count(count, CARD_COUNTS)
    lecture = lecture_service.get_lecture(db, user, lecture_id)
    return service.estimate(
        db, settings, user, lecture, "cards", {"count": count, "kinds": kinds}
    )


@router.post(
    "/lectures/{lecture_id}/generate/cards",
    response_model=GenerationEstimateOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def cards_start(
    lecture_id: int,
    body: CardsStart,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    ai: AnthropicService = Depends(get_ai),  # noqa: B008
):
    lecture = lecture_service.get_lecture(db, user, lecture_id)
    params = {"count": body.count, "kinds": body.kinds}
    service.start_generation(
        db,
        settings,
        ai,
        user,
        lecture,
        "cards",
        params,
        deck_id=body.deck_id,
        new_deck_name=body.new_deck_name,
    )
    _notify(request)
    return service.estimate(db, settings, user, lecture, "cards", params)


@router.get("/lectures/{lecture_id}/generate/quiz", response_model=GenerationEstimateOut)
def quiz_estimate(
    lecture_id: int,
    count: int = 10,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    count = _count(count, QUIZ_COUNTS)
    lecture = lecture_service.get_lecture(db, user, lecture_id)
    return service.estimate(db, settings, user, lecture, "quiz", {"count": count})


@router.post(
    "/lectures/{lecture_id}/generate/quiz",
    response_model=GenerationEstimateOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def quiz_start(
    lecture_id: int,
    body: QuizStart,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    ai: AnthropicService = Depends(get_ai),  # noqa: B008
):
    lecture = lecture_service.get_lecture(db, user, lecture_id)
    params = {"count": body.count}
    service.start_generation(db, settings, ai, user, lecture, "quiz", params)
    _notify(request)
    return service.estimate(db, settings, user, lecture, "quiz", params)


@router.get("/lectures/{lecture_id}/generate/summary", response_model=GenerationEstimateOut)
def summary_estimate(
    lecture_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    lecture = lecture_service.get_lecture(db, user, lecture_id)
    return service.estimate(db, settings, user, lecture, "summary", {})


@router.post(
    "/lectures/{lecture_id}/generate/summary",
    response_model=GenerationEstimateOut,
    status_code=status.HTTP_202_ACCEPTED,
)
def summary_start(
    lecture_id: int,
    request: Request,
    body: SummaryStart | None = None,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    ai: AnthropicService = Depends(get_ai),  # noqa: B008
):
    lecture = lecture_service.get_lecture(db, user, lecture_id)
    service.start_generation(db, settings, ai, user, lecture, "summary", {})
    _notify(request)
    return service.estimate(db, settings, user, lecture, "summary", {})


@router.get("/lectures/{lecture_id}/summary", response_model=SummaryOut)
def get_summary(
    lecture_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    lecture = lecture_service.get_lecture(db, user, lecture_id)
    return service.get_summary(db, lecture)

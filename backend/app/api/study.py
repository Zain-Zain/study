from datetime import datetime

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.timezones import resolve_tz
from app.deps import get_current_user, get_db, get_now
from app.models import User
from app.schemas.study import (
    ReviewBody,
    ReviewOut,
    StudyQueueOut,
    StudySettingsBody,
    StudySettingsOut,
    UndoOut,
)
from app.services import study as service

router = APIRouter(tags=["study"])


@router.get("/study/queue", response_model=StudyQueueOut)
def queue(
    deck_id: int | None = None,
    tz: str | None = None,
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    now: datetime = Depends(get_now),  # noqa: B008
):
    return service.build_queue(db, user, now, resolve_tz(tz), deck_id, limit)


@router.post("/cards/{card_id}/review", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def review_card(
    card_id: int,
    body: ReviewBody,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    now: datetime = Depends(get_now),  # noqa: B008
):
    return service.rate_card(db, user, card_id, body.rating, body.response_ms, now)


@router.delete("/reviews/{review_id}", response_model=UndoOut)
def undo_review(
    review_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    now: datetime = Depends(get_now),  # noqa: B008
):
    return UndoOut(card_id=service.undo_review(db, user, review_id, now))


@router.get("/settings/study", response_model=StudySettingsOut)
def get_study_settings(user: User = Depends(get_current_user)):  # noqa: B008
    return StudySettingsOut(new_cards_per_day=user.new_cards_per_day)


@router.patch("/settings/study", response_model=StudySettingsOut)
def patch_study_settings(
    body: StudySettingsBody,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    user.new_cards_per_day = body.new_cards_per_day
    db.commit()
    return StudySettingsOut(new_cards_per_day=user.new_cards_per_day)

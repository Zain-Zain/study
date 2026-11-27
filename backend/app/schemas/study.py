from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.cards import CardOut

MAX_RESPONSE_MS = 3_600_000


class StudyCardOut(CardOut):
    deck_name: str
    previews: dict[str, int]
    is_new: bool


class StudyQueueOut(BaseModel):
    cards: list[StudyCardOut]
    due_count: int
    new_count: int
    new_limit: int
    new_done_today: int


class ReviewBody(BaseModel):
    rating: int = Field(ge=0, le=5)
    response_ms: int | None = Field(default=None, ge=0)


class ReviewOut(BaseModel):
    review_id: int
    card_id: int
    rating: int
    interval_days: int
    due_at: datetime
    easiness: float
    repetitions: int


class UndoOut(BaseModel):
    card_id: int


class StudySettingsOut(BaseModel):
    new_cards_per_day: int


class StudySettingsBody(BaseModel):
    new_cards_per_day: int = Field(ge=0, le=200)

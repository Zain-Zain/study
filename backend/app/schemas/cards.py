from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

DeckName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
CardType = Literal["qa", "cloze"]
CardStatus = Literal["draft", "approved", "rejected"]
Front = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Back = Annotated[str, StringConstraints(strip_whitespace=True, max_length=4000)]


class DeckCreate(BaseModel):
    name: DeckName


class DeckUpdate(BaseModel):
    name: DeckName


class DeckCounts(BaseModel):
    draft: int = 0
    approved: int = 0
    rejected: int = 0


class DeckOut(BaseModel):
    id: int
    subject_id: int
    name: str
    counts: DeckCounts


class CardCreate(BaseModel):
    type: CardType = "qa"
    front: Front
    back: Back = ""


class CardUpdate(BaseModel):
    type: CardType | None = None
    front: Front | None = None
    back: Back | None = None
    status: CardStatus | None = None


class ApproveBody(BaseModel):
    ids: list[int] | None = None
    supported_drafts: bool = False


class ApproveOut(BaseModel):
    approved: int = Field(ge=0)


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    deck_id: int
    lecture_id: int | None
    lecture_title: str | None = None
    source_slides: list[int]
    type: CardType
    front: str
    back: str
    status: CardStatus
    origin: Literal["ai", "user"]
    support: Literal["supported", "weak"]
    due_at: datetime | None
    interval_days: int
    repetitions: int
    created_at: datetime
    updated_at: datetime

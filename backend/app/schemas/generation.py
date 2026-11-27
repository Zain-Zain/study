from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.cards import DeckName
from app.schemas.lecture import BudgetOut, ReadingJobOut

CardCount = Literal[10, 20, 40]
CardKinds = Literal["qa", "cloze", "mixed"]
QuizCount = Literal[5, 10, 20]


class CardsStart(BaseModel):
    deck_id: int | None = None
    new_deck_name: DeckName | None = None
    count: CardCount = 20
    kinds: CardKinds = "mixed"


class QuizStart(BaseModel):
    count: QuizCount = 10


class SummaryStart(BaseModel):
    pass


class GenerationEstimateOut(BaseModel):
    groups: int
    cached_groups: int
    estimated_cost_usd: Decimal
    worst_case_cost_usd: Decimal
    budget: BudgetOut
    job: ReadingJobOut | None


class SummarySection(BaseModel):
    heading: str
    points: list[str]
    slides: list[int]


class SummaryOut(BaseModel):
    sections: list[SummarySection]
    created_at: datetime


class LastScore(BaseModel):
    correct: int
    total: int


class QuizListOut(BaseModel):
    id: int
    lecture_id: int
    lecture_title: str
    title: str
    question_count: int
    last_score: LastScore | None
    created_at: datetime


class QuestionOut(BaseModel):
    id: int
    position: int
    stem: str
    options: list[str]
    difficulty: str
    source_slides: list[int]


class QuizOut(BaseModel):
    id: int
    lecture_id: int
    lecture_title: str
    title: str
    questions: list[QuestionOut]


class AnswerBody(BaseModel):
    chosen_index: int = Field(ge=0, le=3)


class AnswerOut(BaseModel):
    correct: bool
    correct_index: int
    explanation: str
    source_slides: list[int]

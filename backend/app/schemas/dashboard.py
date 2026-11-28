from datetime import datetime

from pydantic import BaseModel

from app.schemas.generation import LastScore


class ActivityDay(BaseModel):
    date: str
    reviews: int
    quiz_answers: int


class DashboardDeck(BaseModel):
    id: int
    name: str
    subject_id: int
    subject_name: str
    due_count: int
    new_count: int
    approved_count: int
    draft_count: int


class DashboardQuiz(BaseModel):
    id: int
    title: str
    lecture_title: str
    last_score: LastScore | None
    created_at: datetime


class DashboardOut(BaseModel):
    due_count: int
    new_count: int
    reviewed_today: int
    streak_days: int
    activity: list[ActivityDay]
    decks: list[DashboardDeck]
    recent_quizzes: list[DashboardQuiz]
    retention_30d: float | None

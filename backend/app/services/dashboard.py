from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timezones import local_day_bounds
from app.models import Card, Deck, QuizAttempt, Review, Subject, User
from app.schemas.dashboard import (
    ActivityDay,
    DashboardDeck,
    DashboardOut,
    DashboardQuiz,
)
from app.services.quizzes import list_quizzes
from app.services.study import _count, due_cards_query, new_cards_query, new_remaining

ACTIVITY_DAYS = 365  # the contribution grid on the dashboard
RETENTION_DAYS = 30
STREAK_LOOKBACK_DAYS = 365  # streaks longer than this stop counting
RECENT_QUIZZES = 5


def _review_days(
    db: Session, user: User, now: datetime, tz: ZoneInfo
) -> tuple[dict[date, int], int, int]:
    """Reviews per local day over the lookback, plus 30-day totals (all, rating >= 3)."""
    today = now.astimezone(tz).date()
    first = today - timedelta(days=STREAK_LOOKBACK_DAYS - 1)
    start, _ = local_day_bounds(datetime(first.year, first.month, first.day, 12, tzinfo=tz), tz)
    rows = db.execute(
        select(Review.reviewed_at, Review.rating).where(
            Review.user_id == user.id, Review.reviewed_at >= start
        )
    )
    per_day: dict[date, int] = {}
    retention_from = today - timedelta(days=RETENTION_DAYS - 1)
    total = passed = 0
    for reviewed_at, rating in rows:
        day = reviewed_at.astimezone(tz).date()
        per_day[day] = per_day.get(day, 0) + 1
        if day >= retention_from and day <= today:
            total += 1
            passed += rating >= 3
    return per_day, total, passed


def _quiz_days(db: Session, user: User, now: datetime, tz: ZoneInfo) -> dict[date, int]:
    """Quiz questions answered per local day over the activity window."""
    today = now.astimezone(tz).date()
    first = today - timedelta(days=ACTIVITY_DAYS - 1)
    start, _ = local_day_bounds(datetime(first.year, first.month, first.day, 12, tzinfo=tz), tz)
    per_day: dict[date, int] = {}
    for (answered_at,) in db.execute(
        select(QuizAttempt.answered_at).where(
            QuizAttempt.user_id == user.id, QuizAttempt.answered_at >= start
        )
    ):
        day = answered_at.astimezone(tz).date()
        per_day[day] = per_day.get(day, 0) + 1
    return per_day


def _streak(per_day: dict[date, int], today: date) -> int:
    day = today if per_day.get(today) else today - timedelta(days=1)
    streak = 0
    while per_day.get(day):
        streak += 1
        day -= timedelta(days=1)
    return streak


def _deck_rows(
    db: Session, user: User, now: datetime, tz: ZoneInfo, allowed_new: int
) -> list[DashboardDeck]:
    """Per-deck counts from three grouped queries, however many decks there are."""
    due = {
        deck_id: n
        for deck_id, n in db.execute(
            due_cards_query(user, now, tz)
            .with_only_columns(Card.deck_id, func.count())
            .order_by(None)
            .group_by(Card.deck_id)
        )
    }
    new = {
        deck_id: n
        for deck_id, n in db.execute(
            new_cards_query(user)
            .with_only_columns(Card.deck_id, func.count())
            .order_by(None)
            .group_by(Card.deck_id)
        )
    }
    by_status: dict[int, dict[str, int]] = {}
    for deck_id, status, n in db.execute(
        select(Card.deck_id, Card.status, func.count())
        .where(Card.user_id == user.id)
        .group_by(Card.deck_id, Card.status)
    ):
        by_status.setdefault(deck_id, {})[status] = n
    decks = db.execute(
        select(Deck.id, Deck.name, Subject.id, Subject.name)
        .join(Subject, Subject.id == Deck.subject_id)
        .where(Deck.user_id == user.id, Deck.id.in_(by_status))
        .order_by(func.lower(Subject.name), Subject.id, func.lower(Deck.name), Deck.id)
    )
    return [
        DashboardDeck(
            id=deck_id,
            name=name,
            subject_id=subject_id,
            subject_name=subject_name,
            due_count=due.get(deck_id, 0),
            new_count=min(new.get(deck_id, 0), allowed_new),
            approved_count=by_status[deck_id].get("approved", 0),
            draft_count=by_status[deck_id].get("draft", 0),
        )
        for deck_id, name, subject_id, subject_name in decks
    ]


def build_dashboard(db: Session, user: User, now: datetime, tz: ZoneInfo) -> DashboardOut:
    today = now.astimezone(tz).date()
    allowed_new = new_remaining(db, user, now, tz)
    per_day, total, passed = _review_days(db, user, now, tz)
    quiz_days = _quiz_days(db, user, now, tz)
    quizzes = list_quizzes(db, user, None)[:RECENT_QUIZZES]
    return DashboardOut(
        due_count=_count(db, due_cards_query(user, now, tz)),
        new_count=min(allowed_new, _count(db, new_cards_query(user))),
        reviewed_today=per_day.get(today, 0),
        streak_days=_streak(per_day, today),
        activity=[
            ActivityDay(
                date=day.isoformat(),
                reviews=per_day.get(day, 0),
                quiz_answers=quiz_days.get(day, 0),
            )
            for day in (today - timedelta(days=i) for i in range(ACTIVITY_DAYS - 1, -1, -1))
        ],
        decks=_deck_rows(db, user, now, tz, allowed_new),
        recent_quizzes=[
            DashboardQuiz(
                id=q.id,
                title=q.title,
                lecture_title=q.lecture_title,
                last_score=q.last_score,
                created_at=q.created_at,
            )
            for q in quizzes
        ],
        retention_30d=passed / total if total else None,
    )

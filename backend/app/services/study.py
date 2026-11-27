from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.timezones import local_day_bounds
from app.models import Card, Deck, Lecture, Review, User
from app.schemas.study import (
    MAX_RESPONSE_MS,
    ReviewOut,
    StudyCardOut,
    StudyQueueOut,
)
from app.services.cards import card_out, get_card
from app.services.decks import get_deck
from app.study.sm2 import Sm2State, apply_rating, next_due, preview

UNDO_WINDOW = timedelta(minutes=10)


def due_cards_query(
    user: User, now: datetime, tz: ZoneInfo, deck_id: int | None = None
) -> Select:
    """Approved cards due by the end of the user's local today, oldest due first."""
    _, end = local_day_bounds(now, tz)
    query = select(Card).where(
        Card.user_id == user.id,
        Card.status == "approved",
        Card.due_at.is_not(None),
        Card.due_at < end,
    )
    if deck_id is not None:
        query = query.where(Card.deck_id == deck_id)
    return query.order_by(Card.due_at, Card.id)


def new_cards_query(user: User, deck_id: int | None = None) -> Select:
    """Approved cards never reviewed, oldest first. The daily cap is applied by the caller."""
    query = select(Card).where(
        Card.user_id == user.id, Card.status == "approved", Card.due_at.is_(None)
    )
    if deck_id is not None:
        query = query.where(Card.deck_id == deck_id)
    return query.order_by(Card.created_at, Card.id)


def new_done_today(db: Session, user: User, now: datetime, tz: ZoneInfo) -> int:
    """Cards whose first-ever review happened in the user's local day."""
    start, end = local_day_bounds(now, tz)
    return db.scalar(
        select(func.count(Review.id)).where(
            Review.user_id == user.id,
            Review.repetitions_before == 0,
            Review.due_before.is_(None),
            Review.reviewed_at >= start,
            Review.reviewed_at < end,
        )
    ) or 0


def new_remaining(db: Session, user: User, now: datetime, tz: ZoneInfo) -> int:
    return max(0, user.new_cards_per_day - new_done_today(db, user, now, tz))


def _count(db: Session, query: Select) -> int:
    return db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0


def _fetch(db: Session, query: Select, is_new: bool) -> list[StudyCardOut]:
    """Run a card query with deck name and lecture title joined in, in one round trip."""
    rows = db.execute(
        query.join(Deck, Deck.id == Card.deck_id)
        .outerjoin(Lecture, Lecture.id == Card.lecture_id)
        .add_columns(Deck.name, Lecture.title)
    )
    return [
        StudyCardOut(
            **card_out(card, title).model_dump(),
            deck_name=deck_name,
            previews={
                str(q): days
                for q, days in preview(
                    Sm2State(card.easiness, card.repetitions, card.interval_days)
                ).items()
            },
            is_new=is_new,
        )
        for card, deck_name, title in rows
    ]


def build_queue(
    db: Session,
    user: User,
    now: datetime,
    tz: ZoneInfo,
    deck_id: int | None,
    limit: int,
) -> StudyQueueOut:
    if deck_id is not None:
        get_deck(db, user, deck_id)
    done = new_done_today(db, user, now, tz)
    allowed_new = max(0, user.new_cards_per_day - done)

    due_query = due_cards_query(user, now, tz, deck_id)
    due_count = _count(db, due_query)
    new_query = new_cards_query(user, deck_id)
    new_count = min(allowed_new, _count(db, new_query))

    due = _fetch(db, due_query.limit(limit), False)
    room = max(0, limit - len(due))
    new = _fetch(db, new_query.limit(min(room, new_count)), True) if room and new_count else []
    cards = due + new
    return StudyQueueOut(
        cards=cards,
        due_count=due_count,
        new_count=new_count,
        new_limit=user.new_cards_per_day,
        new_done_today=done,
    )


def rate_card(
    db: Session,
    user: User,
    card_id: int,
    rating: int,
    response_ms: int | None,
    now: datetime,
) -> ReviewOut:
    card = get_card(db, user, card_id)
    if card.status != "approved":
        raise AppError(409, "card_not_approved", "Approve this card before studying it.")
    before = Sm2State(card.easiness, card.repetitions, card.interval_days)
    after = apply_rating(before, rating)
    due = next_due(now, after.interval_days)
    review = Review(
        user_id=user.id,
        card_id=card.id,
        rating=rating,
        response_ms=None if response_ms is None else min(response_ms, MAX_RESPONSE_MS),
        reviewed_at=now,
        easiness_before=before.easiness,
        easiness_after=after.easiness,
        repetitions_before=before.repetitions,
        repetitions_after=after.repetitions,
        interval_before=before.interval_days,
        interval_after=after.interval_days,
        due_before=card.due_at,
        due_after=due,
    )
    card.easiness = after.easiness
    card.repetitions = after.repetitions
    card.interval_days = after.interval_days
    card.due_at = due
    card.last_reviewed_at = now
    db.add(review)
    db.commit()
    return ReviewOut(
        review_id=review.id,
        card_id=card.id,
        rating=rating,
        interval_days=after.interval_days,
        due_at=due,
        easiness=after.easiness,
        repetitions=after.repetitions,
    )


def undo_review(db: Session, user: User, review_id: int, now: datetime) -> int:
    review = db.get(Review, review_id)
    if review is None:  # already undone, or never existed: indistinguishable without tombstones
        raise AppError(409, "nothing_to_undo", "There's nothing to undo.")
    if review.user_id != user.id:
        raise AppError(404, "not_found", "Review not found.")
    latest = db.scalars(
        select(Review)
        .where(Review.user_id == user.id)
        .order_by(Review.reviewed_at.desc(), Review.id.desc())
        .limit(1)
    ).one()
    if latest.id != review.id or review.reviewed_at < now - UNDO_WINDOW:
        raise AppError(409, "nothing_to_undo", "There's nothing to undo.")
    card = db.get(Card, review.card_id)
    previous = db.scalars(
        select(Review.reviewed_at)
        .where(Review.card_id == review.card_id, Review.id != review.id)
        .order_by(Review.reviewed_at.desc(), Review.id.desc())
        .limit(1)
    ).first()
    card_id = review.card_id
    if card is not None:
        card.easiness = review.easiness_before
        card.repetitions = review.repetitions_before
        card.interval_days = review.interval_before
        card.due_at = review.due_before
        card.last_reviewed_at = previous
    db.delete(review)
    db.commit()
    return card_id

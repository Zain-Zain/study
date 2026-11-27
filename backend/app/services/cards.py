from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.db import utcnow
from app.generation.cloze import normalise_cloze, parse_cloze
from app.models import Card, Lecture, User
from app.schemas.cards import ApproveBody, CardCreate, CardOut, CardUpdate
from app.services.common import get_owned
from app.services.decks import get_deck


def invalid_cloze() -> AppError:
    return AppError(
        422,
        "invalid_cloze",
        "Cloze cards need 1 or 2 {{c1::hidden}} parts and some visible words.",
    )


def _check(card_type: str, front: str, back: str) -> str:
    """Validate a card and return its front, with cloze numbering normalised."""
    if card_type == "cloze":
        front = normalise_cloze(front)
        if parse_cloze(front) is None:
            raise invalid_cloze()
    elif not back.strip():
        raise AppError(
            422,
            "validation_error",
            "Request validation failed",
            fields={"back": "Question cards need an answer."},
        )
    return front


def card_out(card: Card, lecture_title: str | None) -> CardOut:
    out = CardOut.model_validate(card)
    out.lecture_title = lecture_title
    return out


def _title(db: Session, card: Card) -> str | None:
    if card.lecture_id is None:
        return None
    return db.scalars(select(Lecture.title).where(Lecture.id == card.lecture_id)).first()


def get_card(db: Session, user: User, card_id: int) -> Card:
    return get_owned(db, Card, card_id, user, message="Card not found.")


def list_cards(db: Session, user: User, deck_id: int, status: str | None) -> list[CardOut]:
    deck = get_deck(db, user, deck_id)
    query = (
        select(Card, Lecture.title)
        .outerjoin(Lecture, Lecture.id == Card.lecture_id)
        .where(Card.user_id == user.id, Card.deck_id == deck.id)
        .order_by(Card.lecture_id, func.json_extract(Card.source_slides, "$[0]"), Card.id)
    )
    if status is not None:
        query = query.where(Card.status == status)
    return [card_out(card, title) for card, title in db.execute(query)]


def create_card(db: Session, user: User, deck_id: int, body: CardCreate) -> CardOut:
    deck = get_deck(db, user, deck_id)
    front = _check(body.type, body.front, body.back)
    card = Card(
        user_id=user.id,
        deck_id=deck.id,
        lecture_id=None,
        source_slides=[],
        type=body.type,
        front=front,
        back=body.back,
        status="approved",
        origin="user",
        support="supported",
    )
    db.add(card)
    db.commit()
    return card_out(card, None)


def update_card(db: Session, user: User, card_id: int, body: CardUpdate) -> CardOut:
    card = get_card(db, user, card_id)
    card_type = body.type or card.type
    front = body.front if body.front is not None else card.front
    back = body.back if body.back is not None else card.back
    if body.type is not None or body.front is not None or body.back is not None:
        front = _check(card_type, front, back)
    if card.origin == "ai" and (front != card.front or back != card.back):
        card.support = "supported"  # the user has vouched for it now
    card.type, card.front, card.back = card_type, front, back
    if body.status is not None:
        card.status = body.status
    db.commit()
    return card_out(card, _title(db, card))


def delete_card(db: Session, user: User, card_id: int) -> None:
    db.delete(get_card(db, user, card_id))
    db.commit()


def approve_cards(db: Session, user: User, deck_id: int, body: ApproveBody) -> int:
    deck = get_deck(db, user, deck_id)
    if body.ids is None and not body.supported_drafts:
        raise AppError(
            422,
            "validation_error",
            "Request validation failed",
            fields={"ids": "Give card ids or ask for supported drafts."},
        )
    query = update(Card).where(Card.user_id == user.id, Card.deck_id == deck.id)
    if body.ids is not None:
        query = query.where(Card.id.in_(body.ids))
    if body.supported_drafts:
        query = query.where(Card.status == "draft", Card.support == "supported")
    query = query.where(Card.status != "approved").values(status="approved", updated_at=utcnow())
    result = db.execute(query)
    db.commit()
    return result.rowcount

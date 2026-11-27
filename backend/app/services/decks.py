from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Card, Deck, User
from app.schemas.cards import DeckCounts, DeckOut
from app.services.common import get_owned
from app.services.subjects import get_subject


def _exists(name: str) -> AppError:
    return AppError(409, "deck_exists", f"You already have a deck called '{name}' in this subject.")


def get_deck(db: Session, user: User, deck_id: int) -> Deck:
    return get_owned(db, Deck, deck_id, user, message="Deck not found.")


def _taken(db: Session, user: User, subject_id: int, key: str, exclude_id: int | None = None):
    query = select(Deck.id).where(
        Deck.user_id == user.id, Deck.subject_id == subject_id, Deck.name_key == key
    )
    if exclude_id is not None:
        query = query.where(Deck.id != exclude_id)
    return db.scalars(query).first() is not None


def _commit(db: Session, name: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _exists(name) from None


def _counts(db: Session, user: User, deck_ids: list[int]) -> dict[int, DeckCounts]:
    counts = {i: DeckCounts() for i in deck_ids}
    if deck_ids:
        rows = db.execute(
            select(Card.deck_id, Card.status, func.count())
            .where(Card.user_id == user.id, Card.deck_id.in_(deck_ids))
            .group_by(Card.deck_id, Card.status)
        )
        for deck_id, status, n in rows:
            setattr(counts[deck_id], status, n)
    return counts


def deck_out(db: Session, user: User, deck: Deck) -> DeckOut:
    return _out(deck, _counts(db, user, [deck.id])[deck.id])


def _out(deck: Deck, counts: DeckCounts) -> DeckOut:
    return DeckOut(id=deck.id, subject_id=deck.subject_id, name=deck.name, counts=counts)


def list_decks(db: Session, user: User, subject_id: int) -> list[DeckOut]:
    subject = get_subject(db, user, subject_id)
    decks = list(
        db.scalars(
            select(Deck)
            .where(Deck.user_id == user.id, Deck.subject_id == subject.id)
            .order_by(Deck.name_key)
        )
    )
    counts = _counts(db, user, [d.id for d in decks])
    return [_out(d, counts[d.id]) for d in decks]


def create_deck(db: Session, user: User, subject_id: int, name: str) -> DeckOut:
    subject = get_subject(db, user, subject_id)
    key = name.casefold()
    if _taken(db, user, subject.id, key):
        raise _exists(name)
    deck = Deck(user_id=user.id, subject_id=subject.id, name=name, name_key=key)
    db.add(deck)
    _commit(db, name)
    return _out(deck, DeckCounts())


def rename_deck(db: Session, user: User, deck_id: int, name: str) -> DeckOut:
    deck = get_deck(db, user, deck_id)
    key = name.casefold()
    if _taken(db, user, deck.subject_id, key, exclude_id=deck.id):
        raise _exists(name)
    deck.name = name
    deck.name_key = key
    _commit(db, name)
    return deck_out(db, user, deck)


def delete_deck(db: Session, user: User, deck_id: int) -> None:
    deck = get_deck(db, user, deck_id)
    db.delete(deck)
    db.commit()

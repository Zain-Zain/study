from typing import Literal

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import User
from app.schemas.cards import (
    ApproveBody,
    ApproveOut,
    CardCreate,
    CardOut,
    CardUpdate,
    DeckCreate,
    DeckOut,
    DeckUpdate,
)
from app.services import cards as card_service
from app.services import decks as service

router = APIRouter(tags=["decks"])


@router.get("/subjects/{subject_id}/decks", response_model=list[DeckOut])
def list_decks(
    subject_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.list_decks(db, user, subject_id)


@router.post(
    "/subjects/{subject_id}/decks", response_model=DeckOut, status_code=status.HTTP_201_CREATED
)
def create_deck(
    subject_id: int,
    body: DeckCreate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.create_deck(db, user, subject_id, body.name)


@router.get("/decks/{deck_id}", response_model=DeckOut)
def get_deck(
    deck_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.deck_out(db, user, service.get_deck(db, user, deck_id))


@router.patch("/decks/{deck_id}", response_model=DeckOut)
def rename_deck(
    deck_id: int,
    body: DeckUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.rename_deck(db, user, deck_id, body.name)


@router.delete("/decks/{deck_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_deck(
    deck_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    service.delete_deck(db, user, deck_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/decks/{deck_id}/cards", response_model=list[CardOut])
def list_cards(
    deck_id: int,
    status: Literal["draft", "approved", "rejected"] | None = None,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return card_service.list_cards(db, user, deck_id, status)


@router.post(
    "/decks/{deck_id}/cards", response_model=CardOut, status_code=status.HTTP_201_CREATED
)
def create_card(
    deck_id: int,
    body: CardCreate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return card_service.create_card(db, user, deck_id, body)


@router.post("/decks/{deck_id}/cards/approve", response_model=ApproveOut)
def approve_cards(
    deck_id: int,
    body: ApproveBody,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return {"approved": card_service.approve_cards(db, user, deck_id, body)}


@router.patch("/cards/{card_id}", response_model=CardOut)
def update_card(
    card_id: int,
    body: CardUpdate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return card_service.update_card(db, user, card_id, body)


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_card(
    card_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    card_service.delete_card(db, user, card_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

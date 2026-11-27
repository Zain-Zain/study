from collections.abc import Iterator
from datetime import datetime

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.service import AnthropicService
from app.core.config import Settings
from app.db import utcnow
from app.models import User


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_ai(request: Request) -> AnthropicService:
    return request.app.state.ai


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:  # noqa: B008
    """The local user for now; Phase 9 swaps this body for session-cookie auth."""
    user_id = request.app.state.local_user_id
    return db.scalars(select(User).where(User.id == user_id)).one()


def get_now() -> datetime:
    """The current UTC time; tests override this to move the clock."""
    return utcnow()

from collections.abc import Iterator
from datetime import datetime

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.service import AnthropicService
from app.core.config import Settings
from app.core.errors import AppError
from app.db import utcnow
from app.models import User
from app.services.auth import user_for_token

SESSION_COOKIE = "session"


def get_db(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_ai(request: Request) -> AnthropicService:
    return request.app.state.ai


def get_now() -> datetime:
    """The current UTC time; tests override this to move the clock."""
    return utcnow()


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
    now: datetime = Depends(get_now),  # noqa: B008
) -> User:
    """The local user in local mode, otherwise whoever the session cookie belongs to."""
    if request.app.state.settings.auth_mode == "local":
        user_id = request.app.state.local_user_id
        return db.scalars(select(User).where(User.id == user_id)).one()
    token = request.cookies.get(SESSION_COOKIE)
    user = user_for_token(db, token, now) if token else None
    if user is None:
        raise AppError(401, "not_authenticated", "Please log in.")
    return user

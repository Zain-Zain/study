from typing import Any, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import User

T = TypeVar("T")


def get_owned(db: Session, model: type[T], obj_id: int, user: User, *, message: str) -> T:
    """Fetch a row owned by `user`; a missing row and someone else's row look identical."""
    columns: Any = model
    row = db.scalars(
        select(model).where(columns.id == obj_id, columns.user_id == user.id)
    ).one_or_none()
    if row is None:
        raise AppError(404, "not_found", message)
    return row

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User


def ensure_local_user(db: Session, budget_usd: float) -> User:
    user = db.scalars(select(User).where(User.is_local.is_(True))).first()
    if user is None:
        user = User(is_local=True, monthly_budget_usd=budget_usd)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user

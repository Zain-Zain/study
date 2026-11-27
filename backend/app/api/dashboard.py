from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.timezones import resolve_tz
from app.deps import get_current_user, get_db, get_now
from app.models import User
from app.schemas.dashboard import DashboardOut
from app.services import dashboard as service

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(
    tz: str | None = None,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    now: datetime = Depends(get_now),  # noqa: B008
):
    return service.build_dashboard(db, user, now, resolve_tz(tz))

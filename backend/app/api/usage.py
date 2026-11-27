import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.service import AnthropicService
from app.core.config import Settings
from app.db import utcnow
from app.deps import get_ai, get_app_settings, get_current_user, get_db
from app.models import AiUsage, User
from app.schemas.usage import (
    AiStatusOut,
    UsageBudget,
    UsageByDay,
    UsageByOperation,
    UsageOut,
    UsageTotals,
)
from app.services.usage import effective_budget, month_bounds, spent_usd

router = APIRouter(tags=["usage"])

MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _dec(value) -> Decimal:
    return Decimal(0) if value is None else Decimal(str(value))


@router.get("/usage", response_model=UsageOut)
def get_usage(
    month: Annotated[str | None, Query(pattern=MONTH_RE.pattern)] = None,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
):
    if month is None:
        start, end = month_bounds(utcnow())
    else:
        year, mon = (int(part) for part in month.split("-"))
        start, end = month_bounds(datetime(year, mon, 1, tzinfo=UTC))
    window = (
        AiUsage.user_id == user.id,
        AiUsage.created_at >= start,
        AiUsage.created_at < end,
    )

    t = db.execute(
        select(
            func.count(),
            func.coalesce(func.sum(AiUsage.input_tokens), 0),
            func.coalesce(func.sum(AiUsage.output_tokens), 0),
            func.coalesce(func.sum(AiUsage.cache_creation_input_tokens), 0),
            func.coalesce(func.sum(AiUsage.cache_read_input_tokens), 0),
            func.sum(AiUsage.cost_usd),
        ).where(*window)
    ).one()
    totals = UsageTotals(
        calls=t[0],
        input_tokens=t[1],
        output_tokens=t[2],
        cache_creation_input_tokens=t[3],
        cache_read_input_tokens=t[4],
        cost_usd=_dec(t[5]),
    )

    by_operation = [
        UsageByOperation(
            operation=r[0],
            calls=r[1],
            input_tokens=r[2],
            output_tokens=r[3],
            cost_usd=_dec(r[4]),
        )
        for r in db.execute(
            select(
                AiUsage.operation,
                func.count(),
                func.coalesce(func.sum(AiUsage.input_tokens), 0),
                func.coalesce(func.sum(AiUsage.output_tokens), 0),
                func.sum(AiUsage.cost_usd),
            )
            .where(*window)
            .group_by(AiUsage.operation)
            .order_by(func.sum(AiUsage.cost_usd).desc(), AiUsage.operation)
        )
    ]

    day = func.to_char(func.timezone("UTC", AiUsage.created_at), "YYYY-MM-DD") if db.get_bind().dialect.name == "postgresql" else func.date(AiUsage.created_at)
    by_day = [
        UsageByDay(date=r[0], calls=r[1], cost_usd=_dec(r[2]))
        for r in db.execute(
            select(day, func.count(), func.sum(AiUsage.cost_usd))
            .where(*window)
            .group_by(day)
            .order_by(day)
        )
    ]

    app_cap = Decimal(str(settings.app_monthly_budget_usd))
    user_cap = None if user.is_local else Decimal(str(user.monthly_budget_usd))
    budget = UsageBudget(
        app_cap_usd=app_cap,
        app_spent_usd=spent_usd(db, since=start, until=end),
        user_cap_usd=user_cap,
        user_spent_usd=spent_usd(db, since=start, until=end, user_id=user.id),
    )
    return UsageOut(
        month=f"{start.year:04d}-{start.month:02d}",
        totals=totals,
        by_operation=by_operation,
        by_day=by_day,
        budget=budget,
    )


@router.get("/ai/status", response_model=AiStatusOut)
def ai_status(
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_app_settings),  # noqa: B008
    ai: AnthropicService = Depends(get_ai),  # noqa: B008
):
    b = effective_budget(db, settings, user)
    return AiStatusOut(
        configured=ai.configured,
        model=settings.anthropic_model,
        monthly_cap_usd=b["cap"],
        spent_usd=b["spent"],
        remaining_usd=b["remaining"],
    )

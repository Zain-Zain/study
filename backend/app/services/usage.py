import hashlib
import json
import logging
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai import pricing
from app.ai.errors import BudgetReached, RateLimited
from app.core.config import Settings
from app.db import utcnow
from app.models import AiUsage, GenerationCache, User

log = logging.getLogger(__name__)


def month_bounds(now: datetime) -> tuple[datetime, datetime]:
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    return start, end


def spent_usd(
    db: Session, *, since: datetime, until: datetime, user_id: int | None = None
) -> Decimal:
    stmt = select(func.sum(AiUsage.cost_usd)).where(
        AiUsage.created_at >= since, AiUsage.created_at < until
    )
    if user_id is not None:
        stmt = stmt.where(AiUsage.user_id == user_id)
    total = db.scalar(stmt)
    return Decimal(0) if total is None else Decimal(str(total))


def _over(cap: Decimal, spent: Decimal, worst_case_usd: Decimal) -> BudgetReached | None:
    if spent + worst_case_usd <= cap:
        return None
    if spent >= cap:
        return BudgetReached(cap)  # nothing left at all
    return BudgetReached(cap, worst_case=worst_case_usd, remaining=cap - spent)


def check_budget(db: Session, settings: Settings, user: User, worst_case_usd: Decimal) -> None:
    since, until = month_bounds(utcnow())
    global_cap = Decimal(str(settings.app_monthly_budget_usd))
    error = _over(global_cap, spent_usd(db, since=since, until=until), worst_case_usd)
    if error is not None:
        raise error
    if not user.is_local:
        user_cap = Decimal(str(user.monthly_budget_usd))
        spent = spent_usd(db, since=since, until=until, user_id=user.id)
        error = _over(user_cap, spent, worst_case_usd)
        if error is not None:
            raise error


def check_hourly_limit(db: Session, settings: Settings, user: User) -> None:
    count = db.scalar(
        select(func.count())
        .select_from(AiUsage)
        .where(AiUsage.user_id == user.id, AiUsage.created_at > utcnow() - timedelta(hours=1))
    )
    if count >= settings.ai_hourly_call_limit:
        raise RateLimited()


def usage_figures(model: str, usage: dict | None) -> dict:
    """Token counts and cost for a usage dict, as record_usage stores them."""
    u = usage or {}
    input_tokens = u.get("input_tokens") or 0
    output_tokens = u.get("output_tokens") or 0
    cache_total = u.get("cache_creation_input_tokens") or 0
    cache_read = u.get("cache_read_input_tokens") or 0
    breakdown = u.get("cache_creation") or {}
    write_5m = breakdown.get("ephemeral_5m_input_tokens") or 0
    write_1h = breakdown.get("ephemeral_1h_input_tokens") or 0
    if not breakdown and cache_total:
        write_5m = cache_total  # no breakdown reported: price at the 5-minute rate
    if pricing.price_for(model) is None:
        log.warning("no price for model %r: recording cost 0", model)
        cost = Decimal("0.000000")
    else:
        cost = pricing.cost_usd(
            model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_creation_5m=write_5m,
            cache_creation_1h=write_1h,
            cache_read=cache_read,
        )
    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cache_creation_input_tokens": cache_total,
        "cache_read_input_tokens": cache_read,
        "cost_usd": cost,
    }


def record_usage(
    db: Session,
    *,
    user_id: int,
    lecture_id: int | None,
    operation: str,
    model: str,
    usage: dict | None,
    latency_ms: int,
    status: str,
    error_code: str | None = None,
    request_id: str | None = None,
    cost_override: Decimal | None = None,
    cost_estimated: bool = False,
) -> AiUsage:
    figures = usage_figures(model, usage)
    if cost_override is not None:
        figures["cost_usd"] = cost_override
    row = AiUsage(
        user_id=user_id,
        lecture_id=lecture_id,
        operation=operation,
        model=model,
        **figures,
        cost_estimated=cost_estimated,
        latency_ms=latency_ms,
        status=status,
        error_code=error_code,
        request_id=request_id,
        created_at=utcnow(),
    )
    db.add(row)
    db.flush()
    return row


def cache_key(*, lecture_sha256: str, op: str, params: dict, prompt_version, model: str) -> str:
    payload = json.dumps(
        {
            "lecture": lecture_sha256,
            "op": op,
            "params": params,
            "prompt": prompt_version,
            "model": model,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def cache_get(db: Session, user_id: int, key: str) -> dict | None:
    row = db.scalars(
        select(GenerationCache).where(
            GenerationCache.user_id == user_id, GenerationCache.key == key
        )
    ).first()
    return None if row is None else row.result


def cache_put(
    db: Session, *, user_id: int, key: str, operation: str, result: dict, replace: bool = False
) -> None:
    if replace:
        row = db.scalars(
            select(GenerationCache).where(
                GenerationCache.user_id == user_id, GenerationCache.key == key
            )
        ).first()
        if row is not None:
            row.result = result
            db.flush()
            return
    elif cache_get(db, user_id, key) is not None:
        return
    try:
        with db.begin_nested():
            db.add(
                GenerationCache(user_id=user_id, key=key, operation=operation, result=result)
            )
            db.flush()
    except IntegrityError:
        pass  # a concurrent writer stored the same key first


def effective_budget(db: Session, settings: Settings, user: User) -> dict[str, Decimal]:
    """The cap that bites first this month: the global one, or the user's when it is tighter."""
    since, until = month_bounds(utcnow())
    cap = Decimal(str(settings.app_monthly_budget_usd))
    spent = spent_usd(db, since=since, until=until)
    if not user.is_local:
        user_cap = Decimal(str(user.monthly_budget_usd))
        user_spent = spent_usd(db, since=since, until=until, user_id=user.id)
        if user_cap - user_spent < cap - spent:
            cap, spent = user_cap, user_spent
    return {"cap": cap, "spent": spent, "remaining": max(cap - spent, Decimal(0))}

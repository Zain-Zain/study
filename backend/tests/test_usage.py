from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai import pricing
from app.ai.errors import BudgetReached, RateLimited
from app.db import utcnow
from app.main import create_app
from app.models import AiUsage, Lecture, Subject, User
from app.services import usage as svc

MODEL = "claude-haiku-5-5"


def test_month_bounds():
    start, end = svc.month_bounds(datetime(2026, 11, 27, 10, tzinfo=UTC))
    assert start == datetime(2026, 11, 1, tzinfo=UTC)
    assert end == datetime(2026, 12, 1, tzinfo=UTC)
    start, end = svc.month_bounds(datetime(2026, 12, 31, 23, 59, tzinfo=UTC))
    assert start == datetime(2026, 12, 1, tzinfo=UTC)
    assert end == datetime(2027, 1, 1, tzinfo=UTC)


def make_user(db, *, local, budget=0.25):
    user = User(is_local=local, monthly_budget_usd=budget)
    db.add(user)
    db.flush()
    return user


def add_row(db, user, cost, *, at=None, lecture_id=None):
    row = AiUsage(
        user_id=user.id,
        lecture_id=lecture_id,
        operation="read_slide",
        model=MODEL,
        cost_usd=Decimal(str(cost)),
        latency_ms=1,
        status="ok",
        created_at=at or utcnow(),
    )
    db.add(row)
    db.flush()
    return row


def test_spent_usd_empty_is_decimal_zero(db):
    start, end = svc.month_bounds(utcnow())
    total = svc.spent_usd(db, since=start, until=end)
    assert total == Decimal(0) and isinstance(total, Decimal)


def test_budget_global_cap(db, settings):
    user = make_user(db, local=True)
    now = utcnow()
    start, _ = svc.month_bounds(now)
    add_row(db, user, "4.999", at=start + timedelta(seconds=1))
    add_row(db, user, "10", at=start - timedelta(days=1))
    with pytest.raises(BudgetReached) as exc:
        svc.check_budget(db, settings, user, Decimal("0.002"))
    assert exc.value.cap == Decimal(5)
    svc.check_budget(db, settings, user, Decimal("0.001"))  # equal to the cap is allowed


def test_budget_would_exceed_message(db, settings):
    user = make_user(db, local=True)
    add_row(db, user, "4.50")
    with pytest.raises(BudgetReached) as exc:
        svc.check_budget(db, settings, user, Decimal("0.75"))
    assert exc.value.message == (
        "This could cost up to $0.75, and only $0.50 is left of this month's $5.00 AI budget."
    )
    assert exc.value.code == "budget_reached"


def test_budget_used_up_message_when_spent_reaches_cap(db, settings):
    user = make_user(db, local=True)
    add_row(db, user, "5")
    with pytest.raises(BudgetReached) as exc:
        svc.check_budget(db, settings, user, Decimal("0.01"))
    assert exc.value.message == (
        "This month's AI budget of $5.00 is used up. It resets on the 1st."
    )


def test_budget_per_user_only_when_not_local(db, settings):
    other = make_user(db, local=False, budget=0.25)
    local = make_user(db, local=True, budget=0.25)
    add_row(db, other, "0.25")
    add_row(db, local, "0.25")
    with pytest.raises(BudgetReached) as exc:
        svc.check_budget(db, settings, other, Decimal("0.000001"))
    assert exc.value.cap == Decimal("0.25")
    svc.check_budget(db, settings, local, Decimal("0.000001"))


def test_hourly_limit(db, settings):
    user = make_user(db, local=True)
    old = utcnow() - timedelta(minutes=61)
    for _ in range(300):
        add_row(db, user, "0", at=old)
    svc.check_hourly_limit(db, settings, user)
    for _ in range(300):
        add_row(db, user, "0")
    with pytest.raises(RateLimited):
        svc.check_hourly_limit(db, settings, user)


def test_record_usage_cost(db):
    user = make_user(db, local=True)
    usage = {
        "input_tokens": 1533,
        "output_tokens": 428,
        "cache_creation_input_tokens": 300,
        "cache_read_input_tokens": 1000,
        "cache_creation": {
            "ephemeral_5m_input_tokens": 100,
            "ephemeral_1h_input_tokens": 200,
        },
    }
    row = svc.record_usage(
        db,
        user_id=user.id,
        lecture_id=None,
        operation="read_slide",
        model=MODEL,
        usage=usage,
        latency_ms=250,
        status="refused",
        error_code="ai_refused",
        request_id="req_1",
    )
    expected = pricing.cost_usd(
        MODEL,
        input_tokens=1533,
        output_tokens=428,
        cache_creation_5m=100,
        cache_creation_1h=200,
        cache_read=1000,
    )
    assert row.id is not None
    assert row.cost_usd == expected
    assert (row.status, row.error_code, row.request_id) == ("refused", "ai_refused", "req_1")
    assert row.cache_creation_input_tokens == 300 and row.cache_read_input_tokens == 1000


def test_record_usage_without_response_is_zero(db):
    user = make_user(db, local=True)
    row = svc.record_usage(
        db, user_id=user.id, lecture_id=None, operation="x", model=MODEL, usage=None,
        latency_ms=5, status="error", error_code="ai_unavailable",
    )
    assert row.cost_usd == Decimal(0) and row.input_tokens == 0


def test_cache_roundtrip_and_scope(db):
    a = make_user(db, local=True)
    b = make_user(db, local=False)
    svc.cache_put(db, user_id=a.id, key="k" * 64, operation="op", result={"x": 1})
    assert svc.cache_get(db, a.id, "k" * 64) == {"x": 1}
    assert svc.cache_get(db, b.id, "k" * 64) is None
    svc.cache_put(db, user_id=a.id, key="k" * 64, operation="op", result={"x": 2})
    assert svc.cache_get(db, a.id, "k" * 64) == {"x": 1}


def test_cache_put_survives_a_lost_race(db, monkeypatch):
    a = make_user(db, local=True)
    svc.cache_put(db, user_id=a.id, key="r" * 64, operation="op", result={"x": 1})
    monkeypatch.setattr(svc, "cache_get", lambda *args: None)  # simulate the race
    svc.cache_put(db, user_id=a.id, key="r" * 64, operation="op", result={"x": 2})
    monkeypatch.undo()
    assert svc.cache_get(db, a.id, "r" * 64) == {"x": 1}


def test_cache_key_stable():
    args = {"lecture_sha256": "ab", "op": "summary", "params": {"n": 1}, "model": MODEL}
    k1 = svc.cache_key(prompt_version=1, **args)
    assert k1 == svc.cache_key(prompt_version=1, **args)
    assert len(k1) == 64 and int(k1, 16) >= 0
    assert k1 != svc.cache_key(prompt_version=2, **args)


def test_ai_error_handler(settings):
    app = create_app(settings)

    @app.get("/api/_budget")
    def budget():
        raise BudgetReached(Decimal(5))

    with TestClient(app) as c:
        r = c.get("/api/_budget")
    assert r.status_code == 402
    assert r.json() == {
        "error": {
            "code": "budget_reached",
            "message": "This month's AI budget of $5.00 is used up. It resets on the 1st.",
        }
    }


def test_deleting_lecture_keeps_usage_and_user_cascades(db):
    user = make_user(db, local=True)
    subject = Subject(user_id=user.id, name="A", name_key="a")
    db.add(subject)
    db.flush()
    lecture = Lecture(
        user_id=user.id, subject_id=subject.id, title="L", original_filename="l.pdf",
        sha256="abc", storage_key="k", size_bytes=1, page_count=1, status="ready",
    )
    db.add(lecture)
    db.flush()
    row = add_row(db, user, "0.1", lecture_id=lecture.id)
    db.commit()
    db.delete(lecture)
    db.commit()
    db.expire_all()
    assert db.get(AiUsage, row.id).lecture_id is None
    db.delete(user)
    db.commit()
    assert db.scalars(select(AiUsage)).all() == []


def test_cache_put_replace_overwrites(db):
    a = make_user(db, local=True)
    svc.cache_put(db, user_id=a.id, key="p" * 64, operation="op", result={"x": 1})
    svc.cache_put(db, user_id=a.id, key="p" * 64, operation="op", result={"x": 2}, replace=True)
    assert svc.cache_get(db, a.id, "p" * 64) == {"x": 2}
    svc.cache_put(db, user_id=a.id, key="q" * 64, operation="op", result={"x": 3}, replace=True)
    assert svc.cache_get(db, a.id, "q" * 64) == {"x": 3}

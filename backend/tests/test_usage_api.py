from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.db import utcnow
from app.main import create_app
from app.models import AiUsage, User
from app.services.users import ensure_local_user

MODEL = "claude-haiku-5-5"


def add(db, user_id, cost, *, at, op="slide_vision", inp=100, out=10):
    db.add(
        AiUsage(
            user_id=user_id,
            operation=op,
            model=MODEL,
            input_tokens=inp,
            output_tokens=out,
            cache_creation_input_tokens=5,
            cache_read_input_tokens=7,
            cost_usd=Decimal(cost),
            latency_ms=1,
            status="ok",
            created_at=at,
        )
    )


@pytest.fixture
def api(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def seed(api):
    now = utcnow()
    this_month = now.replace(day=1, hour=1, minute=0, second=0, microsecond=0)
    with api.app.state.session_factory() as db:
        me = ensure_local_user(db, api.app.state.settings.user_monthly_budget_usd)
        other = User(email="o@example.com", monthly_budget_usd=1.0)
        db.add(other)
        db.flush()
        add(db, me.id, "0.010000", at=this_month)
        add(db, me.id, "0.020000", at=this_month)
        add(db, me.id, "0.500000", at=this_month.replace(day=2), op="other_op")
        add(db, other.id, "1.000000", at=this_month)
        add(db, me.id, "0.300000", at=datetime(2020, 5, 3, 12, tzinfo=UTC))
        db.commit()
    return this_month


def test_usage_totals_and_grouping(api):
    seed(api)
    body = api.get("/api/usage").json()
    assert body["month"] == utcnow().strftime("%Y-%m")
    t = body["totals"]
    assert t["calls"] == 3
    assert t["input_tokens"] == 300 and t["output_tokens"] == 30
    assert t["cache_creation_input_tokens"] == 15 and t["cache_read_input_tokens"] == 21
    assert Decimal(t["cost_usd"]) == Decimal("0.53")
    ops = {o["operation"]: o for o in body["by_operation"]}
    assert ops["slide_vision"]["calls"] == 2
    assert Decimal(ops["slide_vision"]["cost_usd"]) == Decimal("0.03")
    assert ops["other_op"]["calls"] == 1
    days = body["by_day"]
    assert [d["calls"] for d in days] == [2, 1]
    assert days[0]["date"].endswith("-01") and days[1]["date"].endswith("-02")


def test_usage_other_month(api):
    seed(api)
    body = api.get("/api/usage", params={"month": "2020-05"}).json()
    assert body["totals"]["calls"] == 1
    assert Decimal(body["totals"]["cost_usd"]) == Decimal("0.3")
    assert body["by_day"][0]["date"] == "2020-05-03"


def test_usage_empty_month(api):
    body = api.get("/api/usage", params={"month": "2019-01"}).json()
    assert body["totals"]["calls"] == 0
    assert body["by_operation"] == [] and body["by_day"] == []


@pytest.mark.parametrize("month", ["2026-13", "2026-00", "abc", "2026-1", ""])
def test_usage_invalid_month(api, month):
    res = api.get("/api/usage", params={"month": month})
    assert res.status_code == 422


def test_budget_includes_other_users_spend_but_totals_do_not(api):
    seed(api)
    body = api.get("/api/usage").json()
    b = body["budget"]
    assert Decimal(b["app_spent_usd"]) == Decimal("1.53")
    assert Decimal(b["app_cap_usd"]) == Decimal(5)
    assert b["user_cap_usd"] is None  # personal mode: global cap governs
    assert Decimal(b["user_spent_usd"]) == Decimal("0.53")


def test_ai_status_unconfigured(api):
    seed(api)
    body = api.get("/api/ai/status").json()
    assert body["configured"] is False
    assert body["model"] == MODEL
    assert Decimal(body["monthly_cap_usd"]) == Decimal(5)
    assert Decimal(body["spent_usd"]) == Decimal("1.53")
    assert Decimal(body["remaining_usd"]) == Decimal("3.47")
    assert "sk-" not in api.get("/api/ai/status").text


def test_ai_status_configured(settings):
    keyed = settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})
    with TestClient(create_app(keyed)) as c:
        body = c.get("/api/ai/status").json()
    assert body["configured"] is True
    assert "sk-ant" not in str(body)

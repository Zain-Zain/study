import json
import logging
from decimal import Decimal

import httpx2
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.ai import pricing
from app.ai.errors import (
    AiAuthFailed,
    AiBadOutput,
    AiNotConfigured,
    AiRefused,
    AiUnavailable,
    BudgetReached,
    PromptTooLarge,
)
from app.ai.prompts import SLIDE_VISION_SYSTEM, SlideReading, slide_vision_messages
from app.db import utcnow
from app.models import AiUsage, User
from app.services.users import ensure_local_user
from tests.anthropic_fake import (
    REQUEST_ID,
    FakeAnthropic,
    error_body,
    make_service,
    variant,
)

MODEL = "claude-haiku-5-5"


@pytest.fixture
def keyed(settings):
    return settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})


@pytest.fixture
def user(db, settings):
    return ensure_local_user(db, settings.user_monthly_budget_usd)


def call(service, db, user, *, estimated=1000, max_tokens=1000):
    return service.parse(
        db,
        user=user,
        operation="read_slide",
        lecture_id=None,
        system=SLIDE_VISION_SYSTEM,
        messages=slide_vision_messages(b"\x89PNG fake", "Gradient"),
        output_format=SlideReading,
        max_tokens=max_tokens,
        effort="low",
        estimated_input_tokens=estimated,
    )


def rows(factory):
    with factory() as fresh:
        return list(fresh.scalars(select(AiUsage).order_by(AiUsage.id)))


def test_parse_success_records_usage(keyed, factory, db, user):
    fake = FakeAnthropic()
    result = call(make_service(keyed, factory, fake), db, user)
    assert isinstance(result, SlideReading)
    assert result.text.startswith("Gradient Descent")
    [row] = rows(factory)
    assert (row.input_tokens, row.output_tokens) == (1512, 162)
    assert row.cost_usd == pricing.cost_usd(MODEL, input_tokens=1512, output_tokens=162)
    assert row.status == "ok"
    assert row.request_id == REQUEST_ID
    assert row.operation == "read_slide"
    body = fake.requests[0]
    assert body["model"] == MODEL
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema"
    for forbidden in ("temperature", "top_p", "top_k", "thinking"):
        assert forbidden not in body


def test_not_configured(settings, factory, db, user):
    fake = FakeAnthropic()
    service = make_service(settings, factory, fake)
    assert service.configured is False
    with pytest.raises(AiNotConfigured):
        call(service, db, user)
    assert fake.calls == 0
    assert rows(factory) == []


def test_unpriced_model(keyed, factory, db, user):
    s = keyed.model_copy(update={"anthropic_model": "claude-other"})
    fake = FakeAnthropic()
    service = make_service(s, factory, fake)
    assert service.configured is False
    with pytest.raises(AiNotConfigured):
        call(service, db, user)
    assert fake.calls == 0


def test_budget_blocks_before_request(keyed, factory, db, user):
    db.add(
        AiUsage(
            user_id=user.id,
            operation="read_slide",
            model=MODEL,
            cost_usd=Decimal(str(keyed.app_monthly_budget_usd)),
            latency_ms=1,
            status="ok",
            created_at=utcnow(),
        )
    )
    db.commit()
    fake = FakeAnthropic()
    with pytest.raises(BudgetReached):
        call(make_service(keyed, factory, fake), db, user)
    assert fake.calls == 0


def test_prompt_too_large(keyed, factory, db, user):
    fake = FakeAnthropic()
    with pytest.raises(PromptTooLarge):
        call(make_service(keyed, factory, fake), db, user, estimated=50_001)
    assert fake.calls == 0
    assert rows(factory) == []


def test_refusal(keyed, factory, db, user):
    fake = FakeAnthropic(variant(stop_reason="refusal", content=[]))
    with pytest.raises(AiRefused):
        call(make_service(keyed, factory, fake), db, user)
    [row] = rows(factory)
    assert row.status == "refused"
    assert (row.input_tokens, row.output_tokens) == (1512, 162)


def test_max_tokens_is_bad_output(keyed, factory, db, user):
    fake = FakeAnthropic(variant(stop_reason="max_tokens", text='{"text":"Gradient De'))
    with pytest.raises(AiBadOutput):
        call(make_service(keyed, factory, fake), db, user)
    [row] = rows(factory)
    assert row.status == "bad_output"
    assert row.output_tokens == 162


def test_invalid_json_is_bad_output(keyed, factory, db, user):
    fake = FakeAnthropic(variant(text="not json"))
    with pytest.raises(AiBadOutput):
        call(make_service(keyed, factory, fake), db, user)
    [row] = rows(factory)
    assert row.status == "bad_output"
    assert row.input_tokens == 1512  # the tokens were spent, so they are recorded


def test_auth_error(keyed, factory, db, user):
    fake = FakeAnthropic((401, error_body("authentication_error", "invalid x-api-key")))
    with pytest.raises(AiAuthFailed):
        call(make_service(keyed, factory, fake), db, user)
    [row] = rows(factory)
    assert row.status == "error"
    assert row.error_code == "ai_auth_failed"
    assert row.input_tokens == 0 and row.cost_usd == 0


def test_overloaded(keyed, factory, db, user):
    fake = FakeAnthropic((529, error_body("overloaded_error", "Overloaded")))
    with pytest.raises(AiUnavailable):
        call(make_service(keyed, factory, fake), db, user)
    [row] = rows(factory)
    assert (row.status, row.error_code) == ("error", "ai_unavailable")


def test_connection_error(keyed, factory, db, user):
    fake = FakeAnthropic(httpx2.ConnectError("no route"))
    with pytest.raises(AiUnavailable):
        call(make_service(keyed, factory, fake), db, user)
    [row] = rows(factory)
    assert (row.status, row.error_code) == ("error", "ai_unavailable")


def test_usage_row_survives_caller_rollback(keyed, factory, db, user):
    call(make_service(keyed, factory, FakeAnthropic()), db, user)
    db.rollback()
    assert len(rows(factory)) == 1


def test_key_never_logged(keyed, factory, db, user, caplog):
    s = keyed.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-SECRET")})
    fake = FakeAnthropic((401, error_body("authentication_error", "invalid x-api-key")))
    caplog.set_level(logging.DEBUG)
    with pytest.raises(AiAuthFailed) as info:
        call(make_service(s, factory, fake), db, user)
    assert caplog.records  # something was logged, so the checks below mean something
    assert "SECRET" not in caplog.text
    assert "SECRET" not in str(info.value) and "SECRET" not in info.value.message
    assert "SECRET" not in json.dumps(fake.requests)
    assert "SECRET" not in repr(rows(factory)[0].__dict__)


def test_unpriced_usage_logs_warning(factory, db, user, caplog):
    from app.services.usage import record_usage

    caplog.set_level(logging.WARNING)
    record_usage(
        db, user_id=user.id, lecture_id=None, operation="x", model="claude-other",
        usage={"input_tokens": 5}, latency_ms=1, status="ok",
    )
    assert "claude-other" in caplog.text


def test_health_uses_service_configured(settings):
    from fastapi.testclient import TestClient

    from app.main import create_app

    s = settings.model_copy(
        update={"anthropic_api_key": SecretStr("sk-test"), "anthropic_model": "claude-other"}
    )
    with TestClient(create_app(s)) as c:
        assert c.get("/api/health").json()["ai"]["configured"] is False


def _pending_subject(db, user):
    from app.models import Subject

    s = Subject(user_id=user.id, name="Pending", name_key="pending")
    db.add(s)
    return s


def test_flushed_uncommitted_write_is_refused(keyed, factory, db, user):
    _pending_subject(db, user)
    db.flush()
    fake = FakeAnthropic()
    with pytest.raises(RuntimeError, match="no pending writes"):
        call(make_service(keyed, factory, fake), db, user)
    assert fake.calls == 0


def test_unflushed_write_is_refused(keyed, factory, db, user):
    _pending_subject(db, user)
    fake = FakeAnthropic()
    with pytest.raises(RuntimeError, match="no pending writes"):
        call(make_service(keyed, factory, fake), db, user)
    assert fake.calls == 0


def test_succeeds_after_caller_commits(keyed, factory, db, user):
    _pending_subject(db, user)
    db.flush()
    db.commit()
    call(make_service(keyed, factory, FakeAnthropic()), db, user)
    assert len(rows(factory)) == 1


def test_usage_write_failure_is_ai_unavailable(keyed, factory, db, user, caplog, monkeypatch):
    from sqlalchemy.exc import OperationalError

    import app.ai.service as service_module

    def boom(*a, **k):
        raise OperationalError("INSERT", {}, Exception("database is locked"))

    monkeypatch.setattr(service_module, "record_usage", boom)
    caplog.set_level(logging.INFO)
    with pytest.raises(AiUnavailable) as info:
        call(make_service(keyed, factory, FakeAnthropic()), db, user)
    assert isinstance(info.value.__cause__, OperationalError)
    infos = [r for r in caplog.records if r.levelno == logging.INFO and "ai call" in r.message]
    assert infos and "in=1512" in infos[0].message and REQUEST_ID in infos[0].message
    assert any(r.levelno == logging.ERROR for r in caplog.records)
    assert caplog.records.index(infos[0]) < caplog.records.index(
        next(r for r in caplog.records if r.levelno == logging.ERROR)
    )


def test_prompt_asks_for_real_line_breaks():
    from app.ai.prompts import PROMPT_VERSION

    assert PROMPT_VERSION == "slide-vision-v2"
    assert "real newline characters" in SLIDE_VISION_SYSTEM
    assert "one line of code per line" in SLIDE_VISION_SYSTEM
    assert "newline" in SlideReading.model_fields["text"].description


def test_debug_logging_keeps_sdk_loggers_at_info():
    from app.core.logging import configure_logging

    root = logging.getLogger()
    names = ("anthropic", "httpx2", "httpcore")
    saved = [(n, logging.getLogger(n).level) for n in names]
    saved_root = root.level
    try:
        for n in names:
            logging.getLogger(n).setLevel(logging.NOTSET)
        root.setLevel(logging.DEBUG)  # what basicConfig does for LOG_LEVEL=DEBUG
        configure_logging("DEBUG")
        for n in names:
            assert logging.getLogger(n).getEffectiveLevel() == logging.INFO
    finally:
        root.setLevel(saved_root)
        for n, level in saved:
            logging.getLogger(n).setLevel(level)


def test_savepoint_rollback_does_not_hide_an_outer_write(keyed, factory, db, user):
    _pending_subject(db, user)
    db.flush()  # outer write, still uncommitted
    nested = db.begin_nested()
    db.add(User(email="nested@example.com", monthly_budget_usd=1.0))
    db.flush()
    nested.rollback()
    fake = FakeAnthropic()
    with pytest.raises(RuntimeError, match="no pending writes"):
        call(make_service(keyed, factory, fake), db, user)
    assert fake.calls == 0


def test_close_without_commit_leaves_no_stale_guard(keyed, factory, user):
    with factory() as first:
        _pending_subject(first, user)
        first.flush()
    # closed without a commit: the write is gone, and so is the guard
    with factory() as fresh:
        call(make_service(keyed, factory, FakeAnthropic()), fresh, user)
    assert len(rows(factory)) == 1


def test_guard_does_not_open_a_connection(keyed, factory, db, user):
    from app.ai.service import _has_pending_writes

    with factory() as fresh:
        assert not fresh.in_transaction()
        assert _has_pending_writes(fresh) is False
        assert not fresh.in_transaction()

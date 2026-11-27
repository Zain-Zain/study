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
    AiError,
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
    with pytest.raises(AiError) as info:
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


def _gen_call(service, db, user, **extra):
    return service.parse(
        db,
        user=user,
        operation="generate_cards",
        lecture_id=None,
        system=extra.pop("system", SLIDE_VISION_SYSTEM),
        messages=slide_vision_messages(b"\x89PNG fake", "Gradient"),
        output_format=SlideReading,
        max_tokens=extra.pop("max_tokens", 16000),
        effort="high",
        estimated_input_tokens=extra.pop("estimated", 5000),
        **extra,
    )


def test_parse_sends_system_blocks_with_cache_control(keyed, factory, db, user):
    blocks = [
        {"type": "text", "text": "Be brief.", "cache_control": {"type": "ephemeral"}},
        {"type": "text", "text": "Slides follow."},
    ]
    fake = FakeAnthropic()
    _gen_call(make_service(keyed, factory, fake), db, user, system=blocks, cache_prefix=True)
    assert fake.requests[0]["system"] == blocks


def test_parse_uses_per_call_timeout(keyed, factory, db, user, monkeypatch):
    service = make_service(keyed, factory, FakeAnthropic())
    client = service._get_client()
    seen = []
    original = client.with_options

    def spy(**kw):
        seen.append(kw)
        return original(**kw)

    monkeypatch.setattr(client, "with_options", spy)
    _gen_call(service, db, user, timeout_s=180)
    assert seen == [{"timeout": 180}]
    seen.clear()
    call(service, db, user)  # no timeout given: client default stays
    assert seen == []


@pytest.mark.parametrize("cache_prefix", [False, True])
@pytest.mark.parametrize("exc", [httpx2.ReadTimeout("slow"), httpx2.ConnectError("no route")])
def test_timeout_and_connection_errors_record_estimated_cost(
    keyed, factory, db, user, exc, cache_prefix
):
    fake = FakeAnthropic(exc)
    with pytest.raises(AiUnavailable):
        _gen_call(make_service(keyed, factory, fake), db, user, cache_prefix=cache_prefix)
    [row] = rows(factory)
    assert (row.status, row.error_code) == ("error", "ai_unavailable")
    assert row.cost_estimated is True
    assert row.cost_usd == pricing.estimate_usd(MODEL, 5000, 16000, cache_write=cache_prefix)
    assert row.cost_usd > 0


@pytest.mark.parametrize(
    ("status", "kind", "code"),
    [
        (400, "invalid_request_error", "ai_bad_output"),
        (403, "permission_error", "ai_auth_failed"),
        (429, "rate_limit_error", "ai_unavailable"),
    ],
)
def test_status_error_mappings(keyed, factory, db, user, status, kind, code):
    fake = FakeAnthropic((status, error_body(kind)))
    with pytest.raises(AiError) as info:
        call(make_service(keyed, factory, fake), db, user)
    assert info.value.code == code
    [row] = rows(factory)
    assert row.error_code == code
    assert row.cost_usd == 0
    assert row.cost_estimated is False


def test_output_config_schema_pinned(keyed, factory, db, user):
    import anthropic

    fake = FakeAnthropic()
    call(make_service(keyed, factory, fake), db, user)
    fmt = fake.requests[0]["output_config"]["format"]
    assert fmt["schema"] == anthropic.transform_schema(SlideReading)


def test_record_retry_only_on_fk_error(keyed, factory, db, user, monkeypatch):
    import app.ai.service as service_module

    real = service_module.record_usage
    seen = []

    def spy(session, **kw):
        seen.append(kw["lecture_id"])
        return real(session, **kw)

    monkeypatch.setattr(service_module, "record_usage", spy)

    # FK failure (lecture 999 does not exist): retried once, without the lecture
    service = make_service(keyed, factory, FakeAnthropic())
    service.parse(
        db, user=user, operation="read_slide", lecture_id=999,
        system=SLIDE_VISION_SYSTEM, messages=slide_vision_messages(b"x", "t"),
        output_format=SlideReading, max_tokens=1000, effort="low",
        estimated_input_tokens=1000,
    )
    assert seen == [999, None]
    [row] = rows(factory)
    assert row.lecture_id is None

    # NOT NULL violation (operation=None): no retry, AiUnavailable
    seen.clear()
    with pytest.raises(AiUnavailable):
        service.parse(
            db, user=user, operation=None, lecture_id=999,
            system=SLIDE_VISION_SYSTEM, messages=slide_vision_messages(b"x", "t"),
            output_format=SlideReading, max_tokens=1000, effort="low",
            estimated_input_tokens=1000,
        )
    assert seen == [999]
    assert len(rows(factory)) == 1


def test_client_closed_on_shutdown(keyed):
    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app(keyed)
    with TestClient(app):
        service = make_service(keyed, app.state.session_factory, FakeAnthropic())
        client = service._get_client()
        app.state.ai = service
        assert not client.is_closed()
    assert client.is_closed()


def test_stream_text_yields_deltas_and_records_once(keyed, factory, db, user):
    from tests.anthropic_fake import sse_body

    fake = FakeAnthropic((200, sse_body(["Hel", "lo"], input_tokens=50, output_tokens=7)))
    stream = make_service(keyed, factory, fake).stream_text(
        db, user=user, operation="assistant", lecture_id=None, system="s",
        messages=[{"role": "user", "content": "hi"}], max_tokens=100, effort="low",
        estimated_input_tokens=10,
    )
    assert list(stream) == ["Hel", "lo"]
    [row] = rows(factory)
    assert (row.operation, row.input_tokens, row.output_tokens, row.status) == (
        "assistant", 50, 7, "ok")
    assert "thinking" not in fake.requests[0]


def _stream(keyed, factory, db, user, body):
    return make_service(keyed, factory, FakeAnthropic((200, body))).stream_text(
        db, user=user, operation="assistant", lecture_id=None, system="s",
        messages=[{"role": "user", "content": "hi"}], max_tokens=100, effort="low",
        estimated_input_tokens=10,
    )


def test_stream_text_in_stream_error_after_text_books_worst_case(keyed, factory, db, user):
    from tests.anthropic_fake import sse_body

    body = sse_body(["Hel"]).split("event: content_block_stop")[0] + (
        'event: error\ndata: {"type": "error", "error": '
        '{"type": "overloaded_error", "message": "x"}}\n\n'
    )
    stream = _stream(keyed, factory, db, user, body)
    assert next(stream) == "Hel"
    with pytest.raises(AiError):
        next(stream)
    [row] = rows(factory)
    assert row.status == "error" and row.cost_estimated and row.cost_usd > 0


def test_stream_text_without_message_stop_books_worst_case_once(keyed, factory, db, user):
    from tests.anthropic_fake import sse_body

    body = sse_body(["Hel", "lo"]).split("event: message_delta")[0]
    stream = _stream(keyed, factory, db, user, body)
    with pytest.raises(AiUnavailable):
        list(stream)
    [row] = rows(factory)
    assert row.status == "error" and row.cost_estimated and row.cost_usd > 0


def test_stream_text_checks_run_before_streaming(keyed, factory, db, user):
    with pytest.raises(PromptTooLarge):
        make_service(keyed, factory, FakeAnthropic()).stream_text(
            db, user=user, operation="assistant", lecture_id=None, system="s",
            messages=[], max_tokens=100, effort="low", estimated_input_tokens=10**9,
        )
    assert rows(factory) == []

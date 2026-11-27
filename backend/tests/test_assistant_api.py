import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from app.main import create_app
from app.models import AiUsage, Message, User
from tests.anthropic_fake import FakeAnthropic, error_body, make_service, sse_body
from tests.reading_seed import seed_ready_lecture


@pytest.fixture
def keyed(settings):
    return settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})


def make_client(keyed, *queued):
    fake = FakeAnthropic(*queued)
    c = TestClient(create_app(keyed))
    c.__enter__()
    c.app.state.ai = make_service(keyed, c.app.state.session_factory, fake)
    c.fake = fake
    return c


@pytest.fixture
def api(keyed):
    c = make_client(keyed, (200, sse_body(["Gradient descent ", "steps downhill [S1] ", "and [S9] and arr[0]."])))
    yield c
    c.__exit__(None, None, None)


def seed(client, **kw):
    return seed_ready_lecture(
        client.app.state.session_factory, client.app.state.settings, flagged=0, plain=2,
        text="Gradient descent steps downhill", **kw,
    )


def events(response) -> list[tuple[str, dict]]:
    out = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        out.append((name.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
    return out


def conv(api, **body) -> int:
    return api.post("/api/assistant/conversations", json=body).json()["id"]


def ask(api, cid, content="What is gradient descent?"):
    return api.post(f"/api/assistant/conversations/{cid}/messages", json={"content": content})


def usage_rows(api):
    with api.app.state.session_factory() as db:
        return list(db.scalars(select(AiUsage)))


def test_stream_order_and_citations(api):
    seed(api)
    cid = conv(api)
    r = ask(api, cid)
    assert r.headers["content-type"].startswith("text/event-stream")
    ev = events(r)
    names = [n for n, _ in ev]
    assert names[0] == "sources" and names[-1] == "done"
    assert set(names[1:-1]) == {"delta"} and len(names) >= 3
    assert ev[0][1]["sources"][0]["slide"] in (1, 2)
    done = ev[-1][1]
    assert done["removed"] == [9]
    assert [c["n"] for c in done["citations"]] == [1]
    detail = api.get(f"/api/assistant/conversations/{cid}").json()
    assert detail["title"] == "What is gradient descent?"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["content"] == "Gradient descent steps downhill [S1] and  and arr[0]."
    assert detail["messages"][1]["id"] == done["message_id"]
    [row] = usage_rows(api)
    assert (row.operation, row.input_tokens, row.output_tokens, row.status) == (
        "assistant", 100, 20, "ok")
    body = api.fake.requests[0]
    assert body["stream"] is True and body["output_config"] == {"effort": "low"}
    assert "[S1] Lecture, slide" in body["messages"][-1]["content"]


def test_history_capped_at_six(api):
    seed(api)
    cid = conv(api)
    with api.app.state.session_factory() as db:
        for i in range(10):
            db.add(Message(conversation_id=cid, role="user" if i % 2 == 0 else "assistant",
                           content=f"m{i}"))
        db.commit()
    ask(api, cid)
    sent = api.fake.requests[0]["messages"]
    assert [m["content"] for m in sent[:-1]] == [f"m{i}" for i in range(4, 10)]


def test_history_drops_leading_assistant_and_merges_same_role(api):
    seed(api)
    cid = conv(api)
    with api.app.state.session_factory() as db:
        for role, content in [("assistant", "a0"), ("user", "u1"), ("user", "u2"),
                              ("assistant", "a3")]:
            db.add(Message(conversation_id=cid, role=role, content=content))
        db.commit()
    ask(api, cid)
    sent = api.fake.requests[0]["messages"]
    assert [(m["role"], m["content"]) for m in sent[:-1]] == [
        ("user", "u1\n\nu2"), ("assistant", "a3")]


def test_budget_reached_is_json_and_stores_nothing(keyed):
    keyed = keyed.model_copy(update={"app_monthly_budget_usd": 0.0})
    api = make_client(keyed, (200, sse_body(["x"])))
    try:
        seed(api)
        cid = conv(api)
        r = ask(api, cid)
        assert r.status_code == 402 and r.json()["error"]["code"] == "budget_reached"
        assert api.get(f"/api/assistant/conversations/{cid}").json()["messages"] == []
        assert api.fake.calls == 0
    finally:
        api.__exit__(None, None, None)


def test_refusal_is_error_event_and_booked(keyed):
    api = make_client(keyed, (200, sse_body(["no"], stop_reason="refusal")))
    try:
        seed(api)
        cid = conv(api)
        ev = events(ask(api, cid))
        assert ev[-1] == ("error", {"code": "ai_refused",
                                    "message": "Claude declined to process this content."})
        assert [m["role"] for m in api.get(
            f"/api/assistant/conversations/{cid}").json()["messages"]] == ["user"]
        [row] = usage_rows(api)
        assert row.status == "refused" and row.output_tokens == 20
    finally:
        api.__exit__(None, None, None)


def test_mid_stream_error_event(keyed):
    api = make_client(keyed, (529, error_body("overloaded_error")))
    try:
        seed(api)
        ev = events(ask(api, conv(api)))
        assert ev[-1][0] == "error" and ev[-1][1]["code"] == "ai_unavailable"
        assert [r.status for r in usage_rows(api)] == ["error"]
    finally:
        api.__exit__(None, None, None)


def test_other_users_conversation_404(api):
    seed(api)
    cid = conv(api)
    with api.app.state.session_factory() as db:
        other = User(email="o@example.com", monthly_budget_usd=1.0)
        db.add(other)
        db.commit()
        api.app.state.local_user_id = other.id
    assert ask(api, cid).status_code == 404
    assert api.get(f"/api/assistant/conversations/{cid}").status_code == 404
    assert api.delete(f"/api/assistant/conversations/{cid}").status_code == 404


def test_nothing_to_search_409(api):
    r = ask(api, conv(api))
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_search"


def test_validation_and_crud(api):
    lecture_id = seed(api)
    cid = conv(api)
    assert ask(api, cid, "   ").status_code == 422
    assert ask(api, cid, "x" * 2001).status_code == 422
    assert api.post("/api/assistant/conversations", json={"lecture_id": 999}).status_code == 404
    assert [c["id"] for c in api.get("/api/assistant/conversations").json()] == [cid]
    assert conv(api, lecture_id=lecture_id) != cid
    assert api.delete(f"/api/assistant/conversations/{cid}").status_code == 204
    assert api.get(f"/api/assistant/conversations/{cid}").status_code == 404


def test_scope_is_passed_to_search(api, monkeypatch):
    lecture_id = seed(api)
    seen = {}
    import app.services.assistant as svc

    real = svc.search

    def spy(db, user, query, **kw):
        seen.update(kw)
        return real(db, user, query, **kw)

    monkeypatch.setattr(svc, "search", spy)
    ask(api, conv(api, lecture_id=lecture_id))
    assert seen == {"subject_id": None, "lecture_id": lecture_id}


def test_failure_after_streaming_is_internal_error_event(api, monkeypatch):
    seed(api)
    cid = conv(api)

    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr("app.services.assistant.finish_answer", boom)
    ev = events(ask(api, cid))
    assert ev[-1] == ("error", {"code": "internal_error",
                                "message": "Something went wrong. Try again."})

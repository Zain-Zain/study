import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from app.jobs.queue import run_pending_jobs
from app.main import create_app
from app.models import Deck, Lecture
from app.services.slide_reading import set_ai_service
from tests.anthropic_fake import FakeAnthropic, make_service
from tests.generation_seed import (
    card,
    cards_response,
    question,
    quiz_response,
    section,
    seed_generation_lecture,
    summary_response,
)
from tests.reading_seed import seed_ready_lecture


@pytest.fixture
def keyed(settings):
    return settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})


@pytest.fixture
def api(keyed):
    fake = FakeAnthropic(cards_response(card(1), card(2, "cloze")))
    with TestClient(create_app(keyed)) as c:
        service = make_service(keyed, c.app.state.session_factory, fake)
        c.app.state.ai = service
        set_ai_service(service)
        c.fake = fake
        yield c


def seed(client, slides=3, **kw):
    return seed_generation_lecture(
        client.app.state.session_factory, client.app.state.settings, slides, **kw
    )


def subject_of(client, lecture_id) -> int:
    with client.app.state.session_factory() as db:
        return db.get(Lecture, lecture_id).subject_id


def new_deck(client, subject_id, name="Week 1") -> int:
    return client.post(f"/api/subjects/{subject_id}/decks", json={"name": name}).json()["id"]


def url(lecture_id, kind) -> str:
    return f"/api/lectures/{lecture_id}/generate/{kind}"


def run(api):
    run_pending_jobs(api.app.state.session_factory, api.app.state.settings)


def test_estimate_numbers(api):
    lecture_id = seed(api, slides=30)
    body = api.get(url(lecture_id, "cards")).json()
    assert (body["groups"], body["cached_groups"]) == (2, 0)
    assert 0 < float(body["estimated_cost_usd"]) < float(body["worst_case_cost_usd"])
    assert body["budget"] == {"cap_usd": "5.0", "spent_usd": "0", "remaining_usd": "5.0"}
    assert body["job"] is None
    assert api.get(url(lecture_id, "quiz") + "?count=20").status_code == 200
    assert api.get(url(lecture_id, "summary")).json()["groups"] == 2


def test_estimate_rejects_bad_params(api):
    lecture_id = seed(api)
    for query in ("count=15", "kinds=other", "count=abc"):
        r = api.get(url(lecture_id, "cards") + "?" + query)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "validation_error"
    assert api.get(url(lecture_id, "quiz") + "?count=10&kinds=x").status_code == 200
    assert api.get(url(lecture_id, "quiz") + "?count=7").status_code == 422


def test_post_cards_runs_end_to_end(api):
    lecture_id = seed(api)
    deck_id = new_deck(api, subject_of(api, lecture_id))
    r = api.post(url(lecture_id, "cards"), json={"deck_id": deck_id, "count": 10})
    assert r.status_code == 202
    assert r.json()["job"]["status"] == "queued"
    assert r.json()["job"]["progress"] == {"done": 0, "total": 1}
    run(api)
    job = api.get(url(lecture_id, "cards")).json()["job"]
    assert job["status"] == "done"
    assert job["result"]["added"] == 2
    cards = api.get(f"/api/decks/{deck_id}/cards").json()
    assert [c["status"] for c in cards] == ["draft", "draft"]
    assert api.get(url(lecture_id, "cards")).json()["cached_groups"] == 0  # count 20 default


def test_new_deck_name_creates_deck_in_lecture_subject(api):
    lecture_id = seed(api)
    sid = subject_of(api, lecture_id)
    r = api.post(url(lecture_id, "cards"), json={"new_deck_name": "Fresh deck"})
    assert r.status_code == 202
    decks = api.get(f"/api/subjects/{sid}/decks").json()
    assert [d["name"] for d in decks] == ["Fresh deck"]
    run(api)
    assert api.get(f"/api/decks/{decks[0]['id']}/cards").json() != []

    # the same name again reuses the deck instead of raising deck_exists
    r = api.post(url(lecture_id, "cards"), json={"new_deck_name": "fresh DECK"})
    assert r.status_code == 202
    assert len(api.get(f"/api/subjects/{sid}/decks").json()) == 1


def test_deck_fields_exactly_one(api):
    lecture_id = seed(api)
    deck_id = new_deck(api, subject_of(api, lecture_id))
    for body in ({}, {"deck_id": deck_id, "new_deck_name": "x"}):
        r = api.post(url(lecture_id, "cards"), json=body)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "validation_error"
        assert "deck_id" in r.json()["error"]["fields"]


def test_deck_from_other_subject_rejected(api):
    lecture_id = seed(api)
    other = api.post("/api/subjects", json={"name": "Other"}).json()["id"]
    deck_id = new_deck(api, other)
    r = api.post(url(lecture_id, "cards"), json={"deck_id": deck_id})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"
    assert "deck_id" in r.json()["error"]["fields"]
    r = api.post(url(lecture_id, "cards"), json={"deck_id": 9999})
    assert r.status_code == 422


def test_deck_of_other_user_rejected(api):
    from app.models import User

    lecture_id = seed(api)
    with api.app.state.session_factory() as db:
        other = User(email="o@example.com", monthly_budget_usd=1.0)
        db.add(other)
        db.flush()
        lecture = db.get(Lecture, lecture_id)
        deck = Deck(user_id=other.id, subject_id=lecture.subject_id, name="x", name_key="x")
        db.add(deck)
        db.commit()
        deck_id = deck.id
    r = api.post(url(lecture_id, "cards"), json={"deck_id": deck_id})
    assert r.status_code == 422


def test_job_running_blocks_any_second_job(api):
    lecture_id = seed(api)
    sid = subject_of(api, lecture_id)
    assert api.post(url(lecture_id, "summary"), json={}).status_code == 202
    for target in (
        api.post(url(lecture_id, "quiz"), json={}),
        api.post(url(lecture_id, "cards"), json={"new_deck_name": "a"}),
        api.post(f"/api/lectures/{lecture_id}/reading"),
        api.post(f"/api/lectures/{lecture_id}/reprocess"),
    ):
        assert target.status_code == 409
        assert target.json()["error"]["code"] == "job_running"
    assert api.get(f"/api/subjects/{sid}/decks").json() == []


def test_reading_blocks_generation(api):
    lecture_id = seed_ready_lecture(
        api.app.state.session_factory, api.app.state.settings, flagged=2, plain=1
    )
    assert api.post(f"/api/lectures/{lecture_id}/reading").status_code == 202
    r = api.post(url(lecture_id, "quiz"), json={})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "job_running")


def test_lecture_not_ready(api):
    pending = seed_ready_lecture(
        api.app.state.session_factory, api.app.state.settings, status="processing"
    )
    r = api.post(url(pending, "quiz"), json={})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "lecture_not_ready")


def test_nothing_to_generate(api):
    empty = seed(api, empty=True)
    r = api.post(url(empty, "quiz"), json={})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "nothing_to_generate")


def test_not_configured(settings):
    with TestClient(create_app(settings)) as c:
        lecture_id = seed_generation_lecture(
            c.app.state.session_factory, settings, 3
        )
        r = c.post(url(lecture_id, "summary"), json={})
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "ai_not_configured"


def test_other_users_lecture_is_404(api):
    lecture_id = seed_ready_lecture(
        api.app.state.session_factory, api.app.state.settings, other_user=True
    )
    assert api.get(url(lecture_id, "cards")).status_code == 404
    assert api.post(url(lecture_id, "summary"), json={}).status_code == 404
    assert api.get(f"/api/lectures/{lecture_id}/summary").status_code == 404


def test_summary_endpoint(api):
    lecture_id = seed(api)
    r = api.get(f"/api/lectures/{lecture_id}/summary")
    assert r.status_code == 404
    assert r.json()["error"] == {"code": "not_found", "message": "No summary yet."}
    api.fake.queue[:] = [summary_response(section("Intro", 1))]
    assert api.post(url(lecture_id, "summary"), json={}).status_code == 202
    run(api)
    body = api.get(f"/api/lectures/{lecture_id}/summary").json()
    assert body["sections"] == [
        {"heading": "Intro", "points": ["topic1 with gradient descent"], "slides": [1]}
    ]
    assert body["created_at"]
    assert api.get(url(lecture_id, "summary")).json()["job"]["result"]["sections"] == 1


def test_quiz_post_and_listing(api):
    lecture_id = seed(api)
    api.fake.queue[:] = [quiz_response(question(1), question(2))]
    r = api.post(url(lecture_id, "quiz"), json={"count": 5})
    assert r.status_code == 202
    run(api)
    quizzes = api.get(f"/api/quizzes?lecture_id={lecture_id}").json()
    assert len(quizzes) == 1
    assert quizzes[0]["title"] == "Lecture quiz 1"
    assert api.get(url(lecture_id, "quiz")).json()["job"]["result"]["quiz_id"] == quizzes[0]["id"]


def test_invalid_post_bodies(api):
    lecture_id = seed(api)
    assert api.post(url(lecture_id, "quiz"), json={"count": 7}).status_code == 422
    assert (
        api.post(url(lecture_id, "cards"), json={"new_deck_name": "a", "count": 5}).status_code
        == 422
    )
    assert (
        api.post(url(lecture_id, "cards"), json={"new_deck_name": "a", "kinds": "x"}).status_code
        == 422
    )
    with api.app.state.session_factory() as db:
        assert db.scalars(select(Deck)).first() is None

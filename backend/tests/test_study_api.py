from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.deps import get_now
from app.models import Card, Deck, Review, Subject, User
from app.study.sm2 import Sm2State, preview
from tests.test_cards_api import setup_deck

NOW = datetime(2026, 11, 27, 12, 0, tzinfo=UTC)


@pytest.fixture
def clock(client):
    state = {"now": NOW}
    client.app.dependency_overrides[get_now] = lambda: state["now"]
    yield state
    client.app.dependency_overrides.pop(get_now, None)


def add(factory, client, did, front="q", status="approved", user_id=None, **kw):
    uid = user_id or client.app.state.local_user_id
    with factory() as db:
        card = Card(user_id=uid, deck_id=did, source_slides=[], type="qa", front=front,
                    back="a", status=status, origin="user", support="supported", **kw)
        db.add(card)
        db.commit()
        return card.id


def queue(client, **params):
    return client.get("/api/study/queue", params=params)


def fronts(r):
    return [c["front"] for c in r.json()["cards"]]


def test_queue_order_and_exclusions(client, factory, clock):
    did = setup_deck(client)
    add(factory, client, did, "due-new", due_at=NOW - timedelta(hours=1))
    add(factory, client, did, "due-old", due_at=NOW - timedelta(days=2))
    add(factory, client, did, "future", due_at=NOW + timedelta(days=2))
    add(factory, client, did, "draft", status="draft")
    add(factory, client, did, "rejected", status="rejected")
    add(factory, client, did, "new-a")
    add(factory, client, did, "new-b")
    with factory() as db:
        other = User(email="o@example.com", monthly_budget_usd=1.0)
        db.add(other)
        db.commit()
        oid = other.id
        s = Subject(user_id=oid, name="T", name_key="t")
        db.add(s)
        db.flush()
        d = Deck(user_id=oid, subject_id=s.id, name="x", name_key="x")
        db.add(d)
        db.commit()
        odeck = d.id
    add(factory, client, odeck, "theirs", user_id=oid)
    r = queue(client)
    assert r.status_code == 200
    assert fronts(r) == ["due-old", "due-new", "new-a", "new-b"]
    body = r.json()
    assert body["due_count"] == 2 and body["new_count"] == 2
    assert body["new_limit"] == 20 and body["new_done_today"] == 0
    assert [c["is_new"] for c in body["cards"]] == [False, False, True, True]
    assert body["cards"][0]["deck_name"] == "Week 1"
    assert queue(client, deck_id=odeck).status_code == 404
    assert queue(client, deck_id=9999).status_code == 404


def test_deck_filter(client, factory, clock):
    a = setup_deck(client)
    sid = client.get("/api/subjects").json()[0]["id"]
    b = client.post(f"/api/subjects/{sid}/decks", json={"name": "Other"}).json()["id"]
    add(factory, client, a, "in-a")
    add(factory, client, b, "in-b")
    assert fronts(queue(client, deck_id=b)) == ["in-b"]


@pytest.mark.parametrize("tz", ["Europe/London", "America/Los_Angeles"])
def test_due_later_today_shows_in_the_morning(client, factory, clock, tz):
    from zoneinfo import ZoneInfo

    did = setup_deck(client)
    zone = ZoneInfo(tz)
    clock["now"] = datetime(2026, 11, 27, 9, 0, tzinfo=zone).astimezone(UTC)
    add(factory, client, did, "evening", due_at=datetime(2026, 11, 27, 23, 0, tzinfo=zone))
    add(factory, client, did, "tomorrow", due_at=datetime(2026, 11, 28, 0, 30, tzinfo=zone))
    assert fronts(queue(client, tz=tz)) == ["evening"]


def test_limit(client, factory, clock):
    did = setup_deck(client)
    for i in range(5):
        add(factory, client, did, f"n{i}")
    r = queue(client, limit=3)
    assert len(r.json()["cards"]) == 3
    assert r.json()["new_count"] == 5
    assert queue(client, limit=0).status_code == 422
    assert queue(client, limit=201).status_code == 422


def test_new_card_cap(client, factory, clock):
    did = setup_deck(client)
    ids = [add(factory, client, did, f"n{i}") for i in range(5)]
    add(factory, client, did, "due", due_at=NOW - timedelta(hours=1))
    client.patch("/api/settings/study", json={"new_cards_per_day": 2})
    r = queue(client)
    assert fronts(r) == ["due", "n0", "n1"] and r.json()["new_count"] == 2
    assert client.post(f"/api/cards/{ids[0]}/review", json={"rating": 4}).status_code == 201
    r = queue(client)
    assert r.json()["new_done_today"] == 1
    assert r.json()["new_count"] == 1
    assert fronts(r) == ["due", "n1"]
    client.post(f"/api/cards/{ids[1]}/review", json={"rating": 4})
    r = queue(client)  # cap used up: only the due card is left
    assert fronts(r) == ["due"] and r.json()["new_count"] == 0
    client.patch("/api/settings/study", json={"new_cards_per_day": 0})
    r = queue(client)
    assert fronts(r) == ["due"] and r.json()["new_count"] == 0


def test_relearned_card_is_not_a_new_card_today(client, factory, clock):
    did = setup_deck(client)
    cid = add(factory, client, did, "x", repetitions=2, interval_days=6, due_at=NOW)
    client.post(f"/api/cards/{cid}/review", json={"rating": 1})
    assert queue(client).json()["new_done_today"] == 0


def test_new_done_today_uses_local_day(client, factory, clock):
    did = setup_deck(client)
    cid = add(factory, client, did)
    clock["now"] = datetime(2026, 11, 28, 7, 30, tzinfo=UTC)
    client.post(f"/api/cards/{cid}/review", json={"rating": 4})
    clock["now"] = datetime(2026, 11, 27, 20, 0, tzinfo=UTC)  # still 27 Nov in LA
    la = queue(client, tz="America/Los_Angeles").json()
    assert la["new_done_today"] == 1
    clock["now"] = datetime(2026, 11, 28, 20, 0, tzinfo=UTC)  # 28 Nov in LA, review was 27th
    assert queue(client, tz="America/Los_Angeles").json()["new_done_today"] == 0
    assert queue(client).json()["new_done_today"] == 1  # but 28 Nov in UTC


def test_bad_tz(client, clock):
    r = queue(client, tz="Mars/Base")
    assert r.status_code == 422
    assert r.json()["error"]["fields"]["tz"]


def test_review_new_card(client, factory, clock):
    did = setup_deck(client)
    cid = add(factory, client, did)
    r = client.post(f"/api/cards/{cid}/review", json={"rating": 4, "response_ms": 5_000_000})
    assert r.status_code == 201
    body = r.json()
    assert body["interval_days"] == 1 and body["repetitions"] == 1
    assert body["due_at"].startswith("2026-11-28T12:00:00")
    assert body["card_id"] == cid and body["rating"] == 4
    with factory() as db:
        row = db.scalars(select(Review)).one()
        assert row.id == body["review_id"]
        assert row.response_ms == 3_600_000
        assert (row.easiness_before, row.repetitions_before, row.interval_before) == (2.5, 0, 0)
        assert row.due_before is None
        assert row.repetitions_after == 1 and row.interval_after == 1
        assert row.due_after == NOW + timedelta(days=1)
        card = db.get(Card, cid)
        assert card.last_reviewed_at == NOW and card.due_at == NOW + timedelta(days=1)


def test_review_validation(client, factory, clock):
    did = setup_deck(client)
    cid = add(factory, client, did)
    for rating in (6, -1):
        assert client.post(f"/api/cards/{cid}/review", json={"rating": rating}).status_code == 422
    assert client.post(f"/api/cards/{cid}/review",
                       json={"rating": 3, "response_ms": -1}).status_code == 422
    draft = add(factory, client, did, status="draft")
    r = client.post(f"/api/cards/{draft}/review", json={"rating": 3})
    assert r.status_code == 409 and r.json()["error"]["code"] == "card_not_approved"
    rejected = add(factory, client, did, status="rejected")
    r = client.post(f"/api/cards/{rejected}/review", json={"rating": 3})
    assert r.status_code == 409 and r.json()["error"]["code"] == "card_not_approved"
    assert client.post("/api/cards/9999/review", json={"rating": 3}).status_code == 404


def test_review_other_users_card_is_404(client, factory, clock):
    setup_deck(client)
    with factory() as db:
        other = User(email="o@example.com", monthly_budget_usd=1.0)
        db.add(other)
        db.flush()
        s = Subject(user_id=other.id, name="T", name_key="t")
        db.add(s)
        db.flush()
        d = Deck(user_id=other.id, subject_id=s.id, name="x", name_key="x")
        db.add(d)
        db.commit()
        oid, odeck = other.id, d.id
    cid = add(factory, client, odeck, user_id=oid)
    assert client.post(f"/api/cards/{cid}/review", json={"rating": 3}).status_code == 404


def test_previews_match_sm2(client, factory, clock):
    did = setup_deck(client)
    add(factory, client, did, "x", easiness=2.1, repetitions=3, interval_days=10,
        due_at=NOW - timedelta(days=1))
    card = queue(client).json()["cards"][0]
    expected = preview(Sm2State(2.1, 3, 10))
    assert card["previews"] == {str(q): d for q, d in expected.items()}
    assert sorted(card["previews"]) == ["0", "1", "2", "3", "4", "5"]


def test_undo_restores_everything(client, factory, clock):
    did = setup_deck(client)
    before_due = NOW - timedelta(days=1)
    last = NOW - timedelta(days=7)
    cid = add(factory, client, did, "orig", easiness=2.36, repetitions=2, interval_days=6,
              due_at=before_due, last_reviewed_at=last)
    with factory() as db:  # the earlier review that set last_reviewed_at
        db.add(Review(user_id=client.app.state.local_user_id, card_id=cid, rating=4,
                      reviewed_at=last, easiness_before=2.5, easiness_after=2.36,
                      repetitions_before=1, repetitions_after=2, interval_before=1,
                      interval_after=6, due_before=last, due_after=before_due))
        db.commit()
    rid = client.post(f"/api/cards/{cid}/review", json={"rating": 5}).json()["review_id"]
    client.patch(f"/api/cards/{cid}", json={"front": "edited"})
    r = client.delete(f"/api/reviews/{rid}")
    assert r.status_code == 200 and r.json() == {"card_id": cid}
    with factory() as db:
        card = db.get(Card, cid)
        assert (card.easiness, card.repetitions, card.interval_days) == (2.36, 2, 6)
        assert card.due_at == before_due and card.last_reviewed_at == last
        assert card.front == "edited"
        assert db.get(Review, rid) is None
    again = client.delete(f"/api/reviews/{rid}")
    assert again.status_code == 409 and again.json()["error"]["code"] == "nothing_to_undo"


def test_undo_of_first_review_clears_state(client, factory, clock):
    did = setup_deck(client)
    cid = add(factory, client, did)
    rid = client.post(f"/api/cards/{cid}/review", json={"rating": 4}).json()["review_id"]
    assert client.delete(f"/api/reviews/{rid}").status_code == 200
    with factory() as db:
        card = db.get(Card, cid)
        assert card.due_at is None and card.last_reviewed_at is None
        assert (card.easiness, card.repetitions, card.interval_days) == (2.5, 0, 0)


def test_undo_only_latest_and_within_window(client, factory, clock):
    did = setup_deck(client)
    a, b = add(factory, client, did, "a"), add(factory, client, did, "b")
    first = client.post(f"/api/cards/{a}/review", json={"rating": 4}).json()["review_id"]
    clock["now"] = NOW + timedelta(minutes=1)
    second = client.post(f"/api/cards/{b}/review", json={"rating": 4}).json()["review_id"]
    r = client.delete(f"/api/reviews/{first}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_undo"
    clock["now"] = NOW + timedelta(minutes=11, seconds=1)
    assert client.delete(f"/api/reviews/{second}").status_code == 409
    clock["now"] = NOW + timedelta(minutes=10, seconds=59)
    assert client.delete(f"/api/reviews/{second}").status_code == 200


def test_undo_other_users_review_looks_missing(client, factory, clock):
    did = setup_deck(client)
    cid = add(factory, client, did)
    with factory() as db:
        other = User(email="o@example.com", monthly_budget_usd=1.0)
        db.add(other)
        db.flush()
        db.add(Review(user_id=other.id, card_id=cid, rating=3, reviewed_at=NOW,
                      easiness_before=2.5, easiness_after=2.5, repetitions_before=0,
                      repetitions_after=1, interval_before=0, interval_after=1,
                      due_before=None, due_after=NOW))
        db.commit()
        rid = db.scalars(select(Review.id)).one()
    r = client.delete(f"/api/reviews/{rid}")
    assert r.status_code == 409 and r.json()["error"]["code"] == "nothing_to_undo"
    assert client.delete("/api/reviews/99999").json() == r.json()


def test_settings(client):
    assert client.get("/api/settings/study").json() == {"new_cards_per_day": 20}
    for n in (0, 200):
        r = client.patch("/api/settings/study", json={"new_cards_per_day": n})
        assert r.status_code == 200 and r.json() == {"new_cards_per_day": n}
        assert client.get("/api/settings/study").json() == {"new_cards_per_day": n}
    for n in (201, -1):
        assert client.patch("/api/settings/study",
                            json={"new_cards_per_day": n}).status_code == 422


def test_chained_undo(client, factory, clock):
    did = setup_deck(client)
    a, b = add(factory, client, did, "a"), add(factory, client, did, "b")
    first = client.post(f"/api/cards/{a}/review", json={"rating": 4}).json()["review_id"]
    clock["now"] = NOW + timedelta(minutes=1)
    second = client.post(f"/api/cards/{b}/review", json={"rating": 4}).json()["review_id"]
    assert client.delete(f"/api/reviews/{second}").status_code == 200
    assert client.delete(f"/api/reviews/{first}").status_code == 200

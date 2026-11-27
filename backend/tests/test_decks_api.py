from sqlalchemy import func, select

from app.models import Card, Deck, Subject, User


def make_subject(client, name="ML"):
    return client.post("/api/subjects", json={"name": name}).json()["id"]


def make_deck(client, sid, name="Week 1"):
    return client.post(f"/api/subjects/{sid}/decks", json={"name": name})


def test_deck_crud(client):
    sid = make_subject(client)
    r = make_deck(client, sid)
    assert r.status_code == 201
    deck = r.json()
    assert deck == {
        "id": deck["id"],
        "subject_id": sid,
        "name": "Week 1",
        "counts": {"draft": 0, "approved": 0, "rejected": 0},
    }
    assert client.get(f"/api/subjects/{sid}/decks").json() == [deck]
    assert client.get(f"/api/decks/{deck['id']}").json() == deck
    r = client.patch(f"/api/decks/{deck['id']}", json={"name": "Midterm"})
    assert r.json()["name"] == "Midterm"
    assert client.delete(f"/api/decks/{deck['id']}").status_code == 204
    assert client.get(f"/api/decks/{deck['id']}").status_code == 404
    assert client.get(f"/api/subjects/{sid}/decks").json() == []


def test_duplicate_name_per_subject(client):
    a, b = make_subject(client, "A"), make_subject(client, "B")
    assert make_deck(client, a, "Week 1").status_code == 201
    r = make_deck(client, a, "WEEK 1")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "deck_exists"
    assert make_deck(client, b, "Week 1").status_code == 201
    other = make_deck(client, a, "Other").json()["id"]
    r = client.patch(f"/api/decks/{other}", json={"name": "week 1"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "deck_exists"
    assert client.patch(f"/api/decks/{other}", json={"name": "OTHER"}).status_code == 200


def test_delete_deck_cascades_cards(client, factory):
    sid = make_subject(client)
    did = make_deck(client, sid).json()["id"]
    client.post(f"/api/decks/{did}/cards", json={"front": "Q", "back": "A"})
    client.delete(f"/api/decks/{did}")
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Card)) == 0


def test_deleting_subject_removes_decks(client, factory):
    sid = make_subject(client)
    did = make_deck(client, sid).json()["id"]
    client.post(f"/api/decks/{did}/cards", json={"front": "Q", "back": "A"})
    client.delete(f"/api/subjects/{sid}")
    with factory() as db:
        assert db.scalar(select(func.count()).select_from(Deck)) == 0
        assert db.scalar(select(func.count()).select_from(Card)) == 0


def test_other_users_deck_is_404(client, factory):
    with factory() as db:
        other = User(email="o@example.test", is_local=False, monthly_budget_usd=1.0)
        db.add(other)
        db.flush()
        subject = Subject(user_id=other.id, name="Secret", name_key="secret")
        db.add(subject)
        db.flush()
        deck = Deck(user_id=other.id, subject_id=subject.id, name="D", name_key="d")
        db.add(deck)
        db.commit()
        sid, did = subject.id, deck.id
    assert client.get(f"/api/subjects/{sid}/decks").status_code == 404
    assert make_deck(client, sid).status_code == 404
    assert client.get(f"/api/decks/{did}").status_code == 404
    assert client.patch(f"/api/decks/{did}", json={"name": "x"}).status_code == 404
    assert client.delete(f"/api/decks/{did}").status_code == 404
    assert client.get(f"/api/decks/{did}/cards").status_code == 404
    assert client.post(f"/api/decks/{did}/cards", json={"front": "q", "back": "a"}).status_code == 404

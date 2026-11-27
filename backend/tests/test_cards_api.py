from sqlalchemy import func, select

from app.models import (
    Card,
    Lecture,
    LectureSummary,
    Quiz,
    QuizQuestion,
    Subject,
)
from tests.test_decks_api import make_deck, make_subject

CLOZE = "The {{c1::mitochondria}} makes ATP for the cell"


def setup_deck(client):
    return make_deck(client, make_subject(client)).json()["id"]


def add_card(client, did, **body):
    body.setdefault("front", "What is ATP?")
    body.setdefault("back", "Energy currency")
    return client.post(f"/api/decks/{did}/cards", json=body)


def seed_lecture(factory, client, title="Lecture one"):
    with factory() as db:
        uid = client.app.state.local_user_id
        subject = db.scalars(select(Subject).where(Subject.user_id == uid)).first()
        lecture = Lecture(
            user_id=uid,
            subject_id=subject.id,
            title=title,
            original_filename="l.pdf",
            sha256="c" * 64,
            storage_key="d" * 32,
            size_bytes=1,
            page_count=1,
            status="ready",
        )
        db.add(lecture)
        db.commit()
        return lecture.id


def seed_cards(factory, client, did, lecture_id, specs):
    """specs: (status, support, first_slide)"""
    uid = client.app.state.local_user_id
    with factory() as db:
        for status, support, slide in specs:
            db.add(
                Card(
                    user_id=uid,
                    deck_id=did,
                    lecture_id=lecture_id,
                    source_slides=[slide],
                    type="qa",
                    front=f"front {slide} {status} {support}",
                    back="b",
                    status=status,
                    origin="ai",
                    support=support,
                )
            )
        db.commit()


def test_user_qa_card(client):
    did = setup_deck(client)
    r = add_card(client, did)
    assert r.status_code == 201
    card = r.json()
    assert card["status"] == "approved" and card["support"] == "supported"
    assert card["origin"] == "user" and card["lecture_id"] is None
    assert card["lecture_title"] is None and card["source_slides"] == []
    assert client.get(f"/api/decks/{did}").json()["counts"]["approved"] == 1


def test_qa_needs_back(client):
    did = setup_deck(client)
    for back in ("", "   "):
        r = add_card(client, did, back=back)
        assert r.status_code == 422
        body = r.json()["error"]
        assert body["code"] == "validation_error" and "back" in body["fields"]
    assert add_card(client, did, front="").status_code == 422


def test_cloze_card_validation(client):
    did = setup_deck(client)
    r = add_card(client, did, type="cloze", front=CLOZE, back="")
    assert r.status_code == 201 and r.json()["type"] == "cloze"
    r = add_card(client, did, type="cloze", front="no spans in this text at all", back="")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_cloze"


def test_patch_keeps_status_and_origin(client, factory):
    did = setup_deck(client)
    lid = seed_lecture(factory, client)
    seed_cards(factory, client, did, lid, [("draft", "weak", 1)])
    card = client.get(f"/api/decks/{did}/cards").json()[0]
    r = client.patch(f"/api/cards/{card['id']}", json={"front": "New front", "back": "New back"})
    out = r.json()
    assert out["front"] == "New front" and out["back"] == "New back"
    assert out["status"] == "draft" and out["origin"] == "ai" and out["support"] == "weak"
    assert out["lecture_title"] == "Lecture one"
    r = client.patch(f"/api/cards/{card['id']}", json={"status": "rejected"})
    assert r.json()["status"] == "rejected"
    assert client.patch("/api/cards/9999", json={"status": "draft"}).status_code == 404


def test_patch_type_change(client):
    did = setup_deck(client)
    qa = add_card(client, did).json()
    r = client.patch(f"/api/cards/{qa['id']}", json={"type": "cloze"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_cloze"
    r = client.patch(f"/api/cards/{qa['id']}", json={"type": "cloze", "front": CLOZE})
    assert r.status_code == 200 and r.json()["type"] == "cloze"
    cloze = add_card(client, did, type="cloze", front=CLOZE, back="").json()
    r = client.patch(f"/api/cards/{cloze['id']}", json={"type": "qa"})
    assert r.status_code == 422 and "back" in r.json()["error"]["fields"]
    r = client.patch(f"/api/cards/{cloze['id']}", json={"type": "qa", "back": "answer"})
    assert r.status_code == 200
    r = client.patch(f"/api/cards/{qa['id']}", json={"front": "no spans in this one"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_cloze"


def test_delete_card(client):
    did = setup_deck(client)
    cid = add_card(client, did).json()["id"]
    assert client.delete(f"/api/cards/{cid}").status_code == 204
    assert client.delete(f"/api/cards/{cid}").status_code == 404


def test_bulk_approve(client, factory):
    did = setup_deck(client)
    lid = seed_lecture(factory, client)
    seed_cards(
        factory,
        client,
        did,
        lid,
        [("draft", "supported", 1), ("draft", "weak", 2), ("draft", "supported", 3),
         ("rejected", "supported", 4), ("approved", "supported", 5)],
    )
    cards = client.get(f"/api/decks/{did}/cards").json()
    r = client.post(f"/api/decks/{did}/cards/approve", json={"supported_drafts": True})
    assert r.json() == {"approved": 2}
    states = {c["source_slides"][0]: c["status"] for c in client.get(f"/api/decks/{did}/cards").json()}
    assert states == {1: "approved", 2: "draft", 3: "approved", 4: "rejected", 5: "approved"}
    weak = next(c["id"] for c in cards if c["source_slides"] == [2])
    r = client.post(f"/api/decks/{did}/cards/approve", json={"ids": [weak, 99999]})
    assert r.json() == {"approved": 1}
    assert client.post(f"/api/decks/{did}/cards/approve", json={}).status_code == 422


def test_approve_ignores_cards_in_other_decks(client, factory):
    sid = make_subject(client)
    a = make_deck(client, sid, "A").json()["id"]
    b = make_deck(client, sid, "B").json()["id"]
    lid = seed_lecture(factory, client)
    seed_cards(factory, client, b, lid, [("draft", "supported", 1)])
    other = client.get(f"/api/decks/{b}/cards").json()[0]["id"]
    r = client.post(f"/api/decks/{a}/cards/approve", json={"ids": [other]})
    assert r.json() == {"approved": 0}


def test_list_filters_and_orders(client, factory):
    did = setup_deck(client)
    lid = seed_lecture(factory, client)
    seed_cards(factory, client, did, lid, [("draft", "weak", 9), ("approved", "supported", 2),
                                           ("rejected", "weak", 5)])
    add_card(client, did)  # user card, no lecture
    cards = client.get(f"/api/decks/{did}/cards").json()
    assert len(cards) == 4
    lectured = [c["source_slides"][0] for c in cards if c["lecture_id"]]
    assert lectured == [2, 5, 9]
    for status in ("draft", "approved", "rejected"):
        got = client.get(f"/api/decks/{did}/cards", params={"status": status}).json()
        assert all(c["status"] == status for c in got)
    assert len(client.get(f"/api/decks/{did}/cards?status=approved").json()) == 2
    assert client.get(f"/api/decks/{did}/cards?status=nope").status_code == 422


def test_card_survives_lecture_delete(client, factory):
    did = setup_deck(client)
    lid = seed_lecture(factory, client)
    seed_cards(factory, client, did, lid, [("approved", "supported", 1)])
    assert client.get(f"/api/decks/{did}/cards").json()[0]["lecture_title"] == "Lecture one"
    assert client.delete(f"/api/lectures/{lid}").status_code == 204
    cards = client.get(f"/api/decks/{did}/cards").json()
    assert len(cards) == 1
    assert cards[0]["lecture_id"] is None and cards[0]["lecture_title"] is None


def test_quiz_and_summary_deleted_with_lecture(client, factory):
    did = setup_deck(client)  # noqa: F841
    lid = seed_lecture(factory, client)
    uid = client.app.state.local_user_id
    with factory() as db:
        quiz = Quiz(user_id=uid, lecture_id=lid, title="Quiz")
        db.add(quiz)
        db.flush()
        db.add(
            QuizQuestion(
                quiz_id=quiz.id, position=0, stem="s", options=["a", "b", "c", "d"],
                correct_index=0, explanation="e", difficulty="easy", source_slides=[1],
            )
        )
        db.add(LectureSummary(user_id=uid, lecture_id=lid, sections=[]))
        db.commit()
    assert client.delete(f"/api/lectures/{lid}").status_code == 204
    with factory() as db:
        for model in (Quiz, QuizQuestion, LectureSummary):
            assert db.scalar(select(func.count()).select_from(model)) == 0

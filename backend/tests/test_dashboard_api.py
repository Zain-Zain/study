from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event

from app.deps import get_now
from app.models import (
    Deck,
    Lecture,
    Quiz,
    QuizAttempt,
    QuizQuestion,
    Review,
    Subject,
    User,
)
from tests.test_cards_api import seed_lecture, setup_deck
from tests.test_decks_api import make_deck, make_subject
from tests.test_study_api import NOW, add

LA = "America/Los_Angeles"


@pytest.fixture
def clock(client):
    state = {"now": NOW}
    client.app.dependency_overrides[get_now] = lambda: state["now"]
    yield state
    client.app.dependency_overrides.pop(get_now, None)


def review(factory, client, card_id, at, rating=4, user_id=None, **kw):
    with factory() as db:
        db.add(
            Review(
                user_id=user_id or client.app.state.local_user_id,
                card_id=card_id,
                rating=rating,
                reviewed_at=at,
                easiness_before=2.5,
                easiness_after=2.5,
                repetitions_before=kw.get("reps", 1),
                repetitions_after=2,
                interval_before=1,
                interval_after=6,
                due_before=kw.get("due_before", at),
                due_after=at + timedelta(days=6),
            )
        )
        db.commit()


def dash(client, **params):
    return client.get("/api/dashboard", params=params)


def test_empty_user(client, clock):
    body = dash(client).json()
    assert body["due_count"] == 0 and body["new_count"] == 0
    assert body["reviewed_today"] == 0 and body["streak_days"] == 0
    assert body["retention_30d"] is None
    assert body["decks"] == [] and body["recent_quizzes"] == []
    assert len(body["activity"]) == 365
    assert all(d["reviews"] == 0 and d["quiz_answers"] == 0 for d in body["activity"])
    assert body["activity"][-1]["date"] == "2026-11-27"
    assert body["activity"][0]["date"] == "2025-11-28"


def test_bad_tz_is_422(client, clock):
    r = dash(client, tz="Mars/Olympus")
    assert r.status_code == 422
    assert "tz" in r.json()["error"]["fields"]


def streak_for(client, factory, days_ago, tz=None):
    did = setup_deck(client)
    cid = add(factory, client, did)
    for n in days_ago:
        review(factory, client, cid, NOW - timedelta(days=n))
    return dash(client, **({"tz": tz} if tz else {})).json()


def test_streak_today_yesterday_and_gap(client, factory, clock):
    body = streak_for(client, factory, [0, 1, 3])
    assert body["streak_days"] == 2
    assert body["reviewed_today"] == 1


def test_streak_only_yesterday_counts(client, factory, clock):
    assert streak_for(client, factory, [1])["streak_days"] == 1


def test_streak_broken_two_days_ago(client, factory, clock):
    assert streak_for(client, factory, [2])["streak_days"] == 0


def test_streak_across_utc_midnight_in_la(client, factory, clock):
    # 05:00 UTC Nov 27 is 21:00 Nov 26 in LA; 02:00 UTC Nov 27 is 18:00 Nov 26 too.
    clock["now"] = datetime(2026, 11, 27, 5, 0, tzinfo=UTC)
    did = setup_deck(client)
    cid = add(factory, client, did)
    review(factory, client, cid, datetime(2026, 11, 27, 2, 0, tzinfo=UTC))  # Nov 26 local
    review(factory, client, cid, datetime(2026, 11, 26, 3, 0, tzinfo=UTC))  # Nov 25 local
    la = dash(client, tz=LA).json()
    assert la["streak_days"] == 2 and la["reviewed_today"] == 1
    assert la["activity"][-1] == {"date": "2026-11-26", "reviews": 1, "quiz_answers": 0}
    assert la["activity"][-2] == {"date": "2026-11-25", "reviews": 1, "quiz_answers": 0}
    utc = dash(client).json()
    assert utc["activity"][-1] == {"date": "2026-11-27", "reviews": 1, "quiz_answers": 0}
    assert utc["activity"][-2] == {"date": "2026-11-26", "reviews": 1, "quiz_answers": 0}


def test_activity_buckets_and_retention(client, factory, clock):
    did = setup_deck(client)
    cid = add(factory, client, did)
    review(factory, client, cid, NOW, rating=5)
    review(factory, client, cid, NOW - timedelta(hours=1), rating=2)
    review(factory, client, cid, NOW - timedelta(days=13), rating=3)
    review(factory, client, cid, NOW - timedelta(days=14), rating=1)
    review(factory, client, cid, NOW - timedelta(days=29), rating=4)
    review(factory, client, cid, NOW - timedelta(days=30), rating=0)  # outside retention
    body = dash(client).json()
    counts = {d["date"]: d["reviews"] for d in body["activity"]}
    assert counts["2026-11-27"] == 2 and counts["2026-11-14"] == 1 and counts["2026-11-13"] == 1
    assert counts["2026-10-29"] == 1 and counts["2026-10-28"] == 1
    assert sum(counts.values()) == 6
    # 30-day window: ratings 5, 2, 3, 1, 4 -> 3 of 5 pass
    assert body["retention_30d"] == pytest.approx(3 / 5)


def test_activity_counts_quiz_answers_per_day(client, factory, clock):
    make_subject(client)
    lid = seed_lecture(factory, client, "Lecture one")
    uid = client.app.state.local_user_id
    with factory() as db:
        other = User(email="q@example.com", monthly_budget_usd=1.0)
        quiz = Quiz(user_id=uid, lecture_id=lid, title="Q")
        db.add_all([other, quiz])
        db.flush()
        q = QuizQuestion(quiz_id=quiz.id, position=0, stem="s", options=["a", "b"],
                         correct_index=0, explanation="e", difficulty="easy")
        db.add(q)
        db.flush()
        for at in (NOW, NOW - timedelta(minutes=5), NOW - timedelta(days=200), NOW - timedelta(days=400)):
            db.add(QuizAttempt(user_id=uid, question_id=q.id, chosen_index=0, correct=True, answered_at=at))
        db.add(QuizAttempt(user_id=other.id, question_id=q.id, chosen_index=0, correct=True, answered_at=NOW))
        db.commit()
    body = dash(client).json()
    answers = {d["date"]: d["quiz_answers"] for d in body["activity"]}
    assert answers["2026-11-27"] == 2  # theirs excluded
    assert answers[(NOW - timedelta(days=200)).date().isoformat()] == 1
    assert sum(answers.values()) == 3  # 400 days ago is outside the year
    assert body["streak_days"] == 0  # streaks stay review-based


def test_deck_counts_match_queue_and_cap(client, factory, clock):
    sid = make_subject(client, "Zoology")
    a = make_deck(client, sid, "Birds").json()["id"]
    b = make_deck(client, sid, "Apes").json()["id"]
    s2 = make_subject(client, "Anatomy")
    c = make_deck(client, s2, "Bones").json()["id"]
    make_deck(client, s2, "Empty")
    for _ in range(3):
        add(factory, client, a)
    add(factory, client, a, due_at=NOW - timedelta(days=1))
    add(factory, client, a, status="draft")
    add(factory, client, b, due_at=NOW + timedelta(hours=3))  # due later today
    add(factory, client, b, due_at=NOW + timedelta(days=3))
    add(factory, client, b)
    add(factory, client, c, status="rejected")
    client.patch("/api/settings/study", json={"new_cards_per_day": 2})
    body = dash(client).json()
    assert [d["name"] for d in body["decks"]] == ["Bones", "Apes", "Birds"]
    bones, apes, birds = body["decks"]
    assert (bones["approved_count"], bones["draft_count"]) == (0, 0)
    assert (bones["due_count"], bones["new_count"]) == (0, 0)
    assert apes["subject_name"] == "Zoology" and apes["subject_id"] == sid
    assert (apes["due_count"], apes["new_count"], apes["approved_count"]) == (1, 1, 3)
    assert (birds["due_count"], birds["new_count"]) == (1, 2)  # 3 new, capped at 2
    assert (birds["approved_count"], birds["draft_count"]) == (4, 1)
    q = client.get("/api/study/queue").json()
    assert body["due_count"] == q["due_count"] == 2
    assert body["new_count"] == q["new_count"] == 2
    for deck in body["decks"]:
        dq = client.get("/api/study/queue", params={"deck_id": deck["id"]}).json()
        assert (deck["due_count"], deck["new_count"]) == (dq["due_count"], dq["new_count"])


def test_cap_reduced_by_todays_first_reviews(client, factory, clock):
    did = setup_deck(client)
    done = add(factory, client, did, due_at=NOW + timedelta(days=1))
    for _ in range(3):
        add(factory, client, did)
    review(factory, client, done, NOW, reps=0, due_before=None)
    client.patch("/api/settings/study", json={"new_cards_per_day": 2})
    body = dash(client).json()
    assert body["new_count"] == 1 == client.get("/api/study/queue").json()["new_count"]
    assert body["decks"][0]["new_count"] == 1


def test_deck_query_count_is_bounded(client, factory, clock):
    sid = make_subject(client)
    counts = []
    for n in (1, 6):
        while len(client.get(f"/api/subjects/{sid}/decks").json()) < n:
            did = make_deck(client, sid, f"d{len(client.get(f'/api/subjects/{sid}/decks').json())}")
            add(factory, client, did.json()["id"])
        seen = []
        engine = client.app.state.session_factory.kw["bind"]

        def count(conn, cursor, statement, *a, seen=seen):
            seen.append(statement)

        event.listen(engine, "before_cursor_execute", count)
        try:
            dash(client)
        finally:
            event.remove(engine, "before_cursor_execute", count)
        counts.append(len(seen))
    assert counts[0] == counts[1]


def test_recent_quizzes_use_last_score_rule(client, factory, clock):
    make_subject(client)
    lid = seed_lecture(factory, client, "Lecture one")
    uid = client.app.state.local_user_id
    with factory() as db:
        qs = []
        for i in range(7):
            quiz = Quiz(user_id=uid, lecture_id=lid, title=f"Quiz {i}")
            db.add(quiz)
            db.flush()
            qs.append(quiz)
        qq = []
        for quiz in (qs[6], qs[5]):
            for pos in range(2):
                q = QuizQuestion(quiz_id=quiz.id, position=pos, stem="s", options=["a", "b"],
                                 correct_index=0, explanation="e", difficulty="easy")
                db.add(q)
                qq.append(q)
        db.flush()
        # quiz 6: first attempt wrong then right on q0, right on q1 -> 2/2
        # quiz 5: only one of two questions attempted -> null
        q6a, q6b, q5a, _ = qq
        for qid, ok in ((q6a.id, False), (q6a.id, True), (q6b.id, True), (q5a.id, True)):
            db.add(QuizAttempt(user_id=uid, question_id=qid, chosen_index=0, correct=ok))
        db.commit()
    quizzes = dash(client).json()["recent_quizzes"]
    assert [q["title"] for q in quizzes] == ["Quiz 6", "Quiz 5", "Quiz 4", "Quiz 3", "Quiz 2"]
    assert quizzes[0]["last_score"] == {"correct": 2, "total": 2}
    assert quizzes[1]["last_score"] is None
    assert quizzes[0]["lecture_title"] == "Lecture one"


def test_other_users_data_excluded(client, factory, clock):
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
        db.flush()
        lecture = Lecture(user_id=oid, subject_id=s.id, title="L", original_filename="l.pdf",
                          sha256="e" * 64, storage_key="f" * 32, size_bytes=1, page_count=1,
                          status="ready")
        db.add(lecture)
        db.flush()
        db.add(Quiz(user_id=oid, lecture_id=lecture.id, title="theirs"))
        db.commit()
        odeck = d.id
    cid = add(factory, client, odeck, "theirs", user_id=oid)
    add(factory, client, odeck, "theirs-due", user_id=oid, due_at=NOW - timedelta(days=1))
    review(factory, client, cid, NOW, user_id=oid)
    body = dash(client).json()
    assert body["due_count"] == 0 and body["new_count"] == 0
    assert body["decks"] == [] and body["recent_quizzes"] == []
    assert body["reviewed_today"] == 0 and body["streak_days"] == 0
    assert body["retention_30d"] is None

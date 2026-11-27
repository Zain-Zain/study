import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.jobs.queue import run_pending_jobs
from app.main import create_app
from app.models import Lecture, Quiz, QuizAttempt, QuizQuestion, User
from app.services.slide_reading import set_ai_service
from tests.anthropic_fake import FakeAnthropic, make_service
from tests.generation_seed import question, quiz_response, seed_generation_lecture


@pytest.fixture
def keyed(settings):
    return settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})


@pytest.fixture
def api(keyed):
    fake = FakeAnthropic(quiz_response(question(1), question(2), question(3)))
    with TestClient(create_app(keyed)) as c:
        service = make_service(keyed, c.app.state.session_factory, fake)
        c.app.state.ai = service
        set_ai_service(service)
        yield c


@pytest.fixture
def quiz(api):
    lecture_id = seed_generation_lecture(api.app.state.session_factory, api.app.state.settings, 3)
    assert api.post(f"/api/lectures/{lecture_id}/generate/quiz", json={"count": 5}).status_code == 202
    run_pending_jobs(api.app.state.session_factory, api.app.state.settings)
    return api.get(f"/api/quizzes?lecture_id={lecture_id}").json()[0]


def correct_of(api, question_id: int) -> int:
    """The stored correct index; options are shuffled when saved, so read it back."""
    with api.app.state.session_factory() as db:
        return db.get(QuizQuestion, question_id).correct_index


def wrong_of(api, question_id: int) -> int:
    return (correct_of(api, question_id) + 1) % 4


def test_get_quiz_hides_answers(api, quiz):
    body = api.get(f"/api/quizzes/{quiz['id']}").json()
    assert body["title"] == "Lecture quiz 1"
    assert body["lecture_title"] == "Lecture"
    assert [q["position"] for q in body["questions"]] == [1, 2, 3]
    q = body["questions"][0]
    assert set(q) == {"id", "position", "stem", "options", "difficulty", "source_slides"}
    assert len(q["options"]) == 4
    assert "correct_index" not in str(body) and "explanation" not in str(body)


def test_answer_endpoint_scores_and_stores_attempt(api, quiz):
    questions = api.get(f"/api/quizzes/{quiz['id']}").json()["questions"]
    base = f"/api/quizzes/{quiz['id']}/questions"
    c0 = correct_of(api, questions[0]["id"])
    r = api.post(f"{base}/{questions[0]['id']}/answer", json={"chosen_index": c0})
    assert r.status_code == 200
    assert r.json() == {
        "correct": True,
        "correct_index": c0,
        "explanation": "Concept1 explains topic1 with gradient descent.",
        "source_slides": [1],
    }
    w1 = wrong_of(api, questions[1]["id"])
    r = api.post(f"{base}/{questions[1]['id']}/answer", json={"chosen_index": w1})
    assert r.json()["correct"] is False
    with api.app.state.session_factory() as db:
        attempts = db.query(QuizAttempt).order_by(QuizAttempt.id).all()
        assert [(a.chosen_index, a.correct) for a in attempts] == [(c0, True), (w1, False)]


def test_answer_validation_and_404s(api, quiz):
    questions = api.get(f"/api/quizzes/{quiz['id']}").json()["questions"]
    qid = questions[0]["id"]
    base = f"/api/quizzes/{quiz['id']}/questions"
    for bad in (4, -1):
        assert api.post(f"{base}/{qid}/answer", json={"chosen_index": bad}).status_code == 422
    assert api.post(f"{base}/99999/answer", json={"chosen_index": 0}).status_code == 404
    assert api.post(
        f"/api/quizzes/99999/questions/{qid}/answer", json={"chosen_index": 0}
    ).status_code == 404
    # a question from another quiz does not answer through this one
    with api.app.state.session_factory() as db:
        lecture = db.query(Lecture).one()
        other = Quiz(user_id=lecture.user_id, lecture_id=lecture.id, title="Other")
        db.add(other)
        db.flush()
        db.add(
            QuizQuestion(quiz_id=other.id, position=1, stem="s", options=["a", "b", "c", "d"],
                         correct_index=0, explanation="e", difficulty="easy", source_slides=[1])
        )
        db.commit()
        other_id = other.id
    r = api.post(f"/api/quizzes/{other_id}/questions/{qid}/answer", json={"chosen_index": 0})
    assert r.status_code == 404


def test_last_score_counts_latest_attempts(api, quiz):
    assert quiz["question_count"] == 3 and quiz["last_score"] is None
    questions = api.get(f"/api/quizzes/{quiz['id']}").json()["questions"]
    base = f"/api/quizzes/{quiz['id']}/questions"

    def answer(i, right):
        qid = questions[i]["id"]
        choice = correct_of(api, qid) if right else wrong_of(api, qid)
        api.post(f"{base}/{qid}/answer", json={"chosen_index": choice})

    def score():
        return api.get(f"/api/quizzes?lecture_id={quiz['lecture_id']}").json()[0]["last_score"]

    answer(0, True)
    answer(1, False)
    assert score() is None  # question 3 has no attempt yet
    answer(2, False)
    assert score() == {"correct": 1, "total": 3}
    answer(1, True)  # retry: the latest attempt counts
    assert score() == {"correct": 2, "total": 3}
    answer(0, False)
    assert score() == {"correct": 1, "total": 3}


def test_list_filters_and_delete(api, quiz):
    assert len(api.get("/api/quizzes").json()) == 1
    assert api.get("/api/quizzes?lecture_id=99999").json() == []
    item = api.get("/api/quizzes").json()[0]
    assert item["lecture_title"] == "Lecture"
    assert api.delete(f"/api/quizzes/{quiz['id']}").status_code == 204
    assert api.get(f"/api/quizzes/{quiz['id']}").status_code == 404
    assert api.get("/api/quizzes").json() == []
    assert api.delete(f"/api/quizzes/{quiz['id']}").status_code == 404
    with api.app.state.session_factory() as db:
        assert db.query(QuizQuestion).count() == 0


def test_other_users_quiz_is_404(api, quiz):
    with api.app.state.session_factory() as db:
        quiz_row = db.get(Quiz, quiz["id"])
        other = User(email="o@example.com", monthly_budget_usd=1.0)
        db.add(other)
        db.flush()
        quiz_row.user_id = other.id
        db.commit()
    assert api.get(f"/api/quizzes/{quiz['id']}").status_code == 404
    assert api.get("/api/quizzes").json() == []

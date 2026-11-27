from decimal import Decimal

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, func, select

from app.ai.errors import BudgetReached
from app.core.errors import AppError
from app.db import utcnow
from app.jobs.queue import run_pending_jobs
from app.models import (
    AiUsage,
    Card,
    Deck,
    GenerationCache,
    Job,
    Lecture,
    LectureSummary,
    Quiz,
    QuizQuestion,
)
from app.services.generation import start_generation
from app.services.slide_reading import set_ai_service
from app.services.usage import record_usage
from app.services.users import ensure_local_user
from tests.anthropic_fake import FakeAnthropic, make_service, variant
from tests.generation_seed import (
    card,
    cards_response,
    question,
    quiz_response,
    section,
    seed_generation_lecture,
    summary_response,
)

MODEL = "claude-haiku-5-5"


@pytest.fixture
def keyed(settings):
    return settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})


def setup(factory, keyed, fake, slides=3, **seed):
    lecture_id = seed_generation_lecture(factory, keyed, slides, **seed)
    service = make_service(keyed, factory, fake)
    set_ai_service(service)
    return lecture_id, service


def make_deck(factory, lecture_id, name="Week 1") -> int:
    with factory() as db:
        lecture = db.get(Lecture, lecture_id)
        deck = Deck(
            user_id=lecture.user_id,
            subject_id=lecture.subject_id,
            name=name,
            name_key=name.casefold(),
        )
        db.add(deck)
        db.commit()
        return deck.id


def start(factory, keyed, service, lecture_id, kind="cards", params=None, **kw):
    params = params or {"count": 10, "kinds": "mixed"} if kind == "cards" else params or {}
    if kind == "quiz":
        params = params or {"count": 5}
    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        lecture = db.get(Lecture, lecture_id)
        return start_generation(db, keyed, service, user, lecture, kind, params, **kw).id


def start_cards(factory, keyed, service, lecture_id, deck_id, **params):
    p = {"count": 10, "kinds": "mixed", **params}
    return start(factory, keyed, service, lecture_id, "cards", p, deck_id=deck_id)


def job_row(factory, job_id) -> Job:
    with factory() as db:
        return db.get(Job, job_id)


def count(factory, model) -> int:
    with factory() as db:
        return db.scalar(select(func.count()).select_from(model))


def cards_in(factory, deck_id) -> list[Card]:
    with factory() as db:
        return list(db.scalars(select(Card).where(Card.deck_id == deck_id).order_by(Card.id)))


def test_cards_job_adds_drafts_with_citations_and_support(factory, keyed):
    fake = FakeAnthropic(
        cards_response(
            card(1),
            card(2, "cloze"),
            card(3, back="zebra giraffe unrelated nonsense words"),
            card(1, slides=[99]),
        )
    )
    lecture_id, service = setup(factory, keyed, fake)
    deck_id = make_deck(factory, lecture_id)
    job_id = start_cards(factory, keyed, service, lecture_id, deck_id)

    run_pending_jobs(factory, keyed)

    cards = cards_in(factory, deck_id)
    assert [(c.type, c.source_slides, c.support) for c in cards] == [
        ("qa", [1], "supported"),
        ("cloze", [2], "supported"),
        ("qa", [3], "weak"),
    ]
    assert all(c.status == "draft" and c.origin == "ai" for c in cards)
    assert all(c.lecture_id == lecture_id for c in cards)
    job = job_row(factory, job_id)
    assert (job.status, job.progress_done, job.progress_total) == ("done", 1, 1)
    assert job.payload["result"] == {
        "added": 3,
        "weak": 1,
        "dropped": {"citation": 1, "cloze": 0, "duplicate": 0, "shape": 0},
        "skipped_groups": 0,
        "deck_id": deck_id,
    }
    assert count(factory, AiUsage) == 1
    assert count(factory, GenerationCache) == 1
    request = fake.requests[0]
    assert request["system"][1]["cache_control"] == {"type": "ephemeral"}
    assert request["max_tokens"] == 16000


def test_second_run_is_free_and_adds_nothing(factory, keyed):
    fake = FakeAnthropic(cards_response(card(1), card(2)))
    lecture_id, service = setup(factory, keyed, fake)
    deck_id = make_deck(factory, lecture_id)
    start_cards(factory, keyed, service, lecture_id, deck_id)
    run_pending_jobs(factory, keyed)
    assert fake.calls == 1

    job_id = start_cards(factory, keyed, service, lecture_id, deck_id)
    run_pending_jobs(factory, keyed)

    assert fake.calls == 1
    assert count(factory, AiUsage) == 1
    job = job_row(factory, job_id)
    assert job.status == "done"
    assert job.payload["result"]["added"] == 0
    assert job.payload["result"]["dropped"]["duplicate"] == 2
    assert len(cards_in(factory, deck_id)) == 2


def test_cards_across_groups_dedupe_against_earlier_groups(factory, keyed):
    fake = FakeAnthropic(
        cards_response(card(1), card(2)),
        cards_response(card(1, slides=[26]), card(26)),
    )
    lecture_id, service = setup(factory, keyed, fake, slides=30)
    deck_id = make_deck(factory, lecture_id)
    job_id = start_cards(factory, keyed, service, lecture_id, deck_id, count=20)

    run_pending_jobs(factory, keyed)

    job = job_row(factory, job_id)
    assert (job.status, job.progress_done, job.progress_total) == ("done", 2, 2)
    assert fake.calls == 2
    assert job.payload["result"]["added"] == 3
    assert job.payload["result"]["dropped"]["duplicate"] == 1
    assert len(cards_in(factory, deck_id)) == 3


def seed_spend(factory, keyed, amount: Decimal) -> None:
    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        record_usage(db, user_id=user.id, lecture_id=None, operation="seed", model=MODEL,
                     usage=None, latency_ms=0, status="ok")
        db.execute(AiUsage.__table__.update().values(cost_usd=amount, created_at=utcnow()))
        db.commit()


def worst_case(factory, keyed, service, lecture_id, kind="cards", params=None) -> Decimal:
    from app.services.generation import estimate

    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        out = estimate(db, keyed, user, db.get(Lecture, lecture_id), kind,
                       params or {"count": 10, "kinds": "mixed"})
    return out.worst_case_cost_usd


def test_start_refused_on_worst_case_of_uncached_groups(factory, keyed):
    fake = FakeAnthropic(cards_response(card(1)), cards_response(card(26)))
    lecture_id, service = setup(factory, keyed, fake, slides=30)
    deck_id = make_deck(factory, lecture_id)
    worst = worst_case(factory, keyed, service, lecture_id)
    assert worst > 0
    keyed.app_monthly_budget_usd = float(worst) * 0.9
    with pytest.raises(BudgetReached) as exc:
        start_cards(factory, keyed, service, lecture_id, deck_id)
    assert exc.value.code == "budget_reached"
    assert count(factory, Job) == 0

    # Cached groups cost nothing, so with every group cached the same budget is enough.
    keyed.app_monthly_budget_usd = float(worst) * 1.1
    start_cards(factory, keyed, service, lecture_id, deck_id)
    run_pending_jobs(factory, keyed)
    keyed.app_monthly_budget_usd = float(worst) * 0.9
    assert worst_case(factory, keyed, service, lecture_id) == 0
    start_cards(factory, keyed, service, lecture_id, deck_id)


def test_budget_hit_midway_keeps_earlier_groups(factory, keyed):
    def spend_after_first(_body):
        if fake.calls == 1:
            seed_spend(factory, keyed, Decimal(str(keyed.app_monthly_budget_usd)) - Decimal("0.001"))

    fake = FakeAnthropic(cards_response(card(1)), cards_response(card(26)), hook=spend_after_first)
    lecture_id, service = setup(factory, keyed, fake, slides=30)
    deck_id = make_deck(factory, lecture_id)
    job_id = start_cards(factory, keyed, service, lecture_id, deck_id)

    run_pending_jobs(factory, keyed)

    job = job_row(factory, job_id)
    assert job.status == "failed"
    assert job.error.startswith("This could cost up to $")
    assert fake.calls == 1
    assert [c.source_slides for c in cards_in(factory, deck_id)] == [[1]]
    assert job.progress_done == 1
    assert job.payload["result"]["added"] == 1


def test_nothing_to_generate(factory, keyed):
    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake, empty=True)
    deck_id = make_deck(factory, lecture_id)
    with pytest.raises(AppError) as exc:
        start_cards(factory, keyed, service, lecture_id, deck_id)
    assert exc.value.status_code == 409
    assert exc.value.code == "nothing_to_generate"
    assert exc.value.message == "This lecture has no slide text to work from."
    assert count(factory, Job) == 0


def test_cache_row_committed_before_cards(factory, keyed, monkeypatch):
    import app.services.generation as gen

    fake = FakeAnthropic(cards_response(card(1)))
    lecture_id, service = setup(factory, keyed, fake)
    deck_id = make_deck(factory, lecture_id)
    job_id = start_cards(factory, keyed, service, lecture_id, deck_id)
    real = gen.check_cards
    calls = []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("insert failed")
        return real(*args, **kwargs)

    monkeypatch.setattr(gen, "check_cards", flaky)

    run_pending_jobs(factory, keyed)

    assert job_row(factory, job_id).status == "failed"
    assert count(factory, GenerationCache) == 1
    assert cards_in(factory, deck_id) == []

    start_cards(factory, keyed, service, lecture_id, deck_id)
    run_pending_jobs(factory, keyed)
    assert fake.calls == 1  # the second run used the cache
    assert len(cards_in(factory, deck_id)) == 1


def test_refused_group_skipped_job_continues(factory, keyed):
    fake = FakeAnthropic(
        variant(stop_reason="refusal", content=[]),
        cards_response(card(26)),
    )
    lecture_id, service = setup(factory, keyed, fake, slides=30)
    deck_id = make_deck(factory, lecture_id)
    job_id = start_cards(factory, keyed, service, lecture_id, deck_id)

    run_pending_jobs(factory, keyed)

    job = job_row(factory, job_id)
    assert job.status == "done"
    assert job.payload["result"]["skipped_groups"] == 1
    assert job.payload["result"]["added"] == 1
    assert count(factory, GenerationCache) == 1


def test_bad_output_group_skipped(factory, keyed):
    fake = FakeAnthropic(variant(text="not json at all"))
    lecture_id, service = setup(factory, keyed, fake)
    deck_id = make_deck(factory, lecture_id)
    job_id = start_cards(factory, keyed, service, lecture_id, deck_id)
    run_pending_jobs(factory, keyed)
    job = job_row(factory, job_id)
    assert job.status == "done"
    assert job.payload["result"]["skipped_groups"] == 1
    assert job.payload["result"]["added"] == 0


def test_quiz_job_creates_quiz_titled(factory, keyed):
    fake = FakeAnthropic(
        quiz_response(question(1), question(1, options=["a", "a", "b", "c"]), question(2)),
        quiz_response(question(1, slides=[26]), question(26)),
    )
    lecture_id, service = setup(factory, keyed, fake, slides=30)
    job_id = start(factory, keyed, service, lecture_id, "quiz", {"count": 10})

    run_pending_jobs(factory, keyed)

    job = job_row(factory, job_id)
    assert job.status == "done"
    with factory() as db:
        quiz = db.scalars(select(Quiz)).one()
        assert quiz.title == "Lecture quiz 1"
        questions = list(
            db.scalars(
                select(QuizQuestion).where(QuizQuestion.quiz_id == quiz.id).order_by(
                    QuizQuestion.position
                )
            )
        )
    assert [q.position for q in questions] == [1, 2, 3]
    assert [q.source_slides for q in questions] == [[1], [2], [26]]
    result = job.payload["result"]
    assert result["quiz_id"] == quiz.id
    assert result["added"] == 3
    assert result["dropped"]["shape"] == 1
    assert result["dropped"]["duplicate"] == 1

    start(factory, keyed, service, lecture_id, "quiz", {"count": 10})
    run_pending_jobs(factory, keyed)
    with factory() as db:
        assert sorted(db.scalars(select(Quiz.title))) == ["Lecture quiz 1", "Lecture quiz 2"]


def test_quiz_with_nothing_accepted_makes_no_quiz(factory, keyed):
    fake = FakeAnthropic(quiz_response(question(1, slides=[99])))
    lecture_id, service = setup(factory, keyed, fake)
    job_id = start(factory, keyed, service, lecture_id, "quiz", {"count": 5})
    run_pending_jobs(factory, keyed)
    job = job_row(factory, job_id)
    assert job.status == "done"
    assert job.payload["result"]["quiz_id"] is None
    assert count(factory, Quiz) == 0


def test_summary_replaces_previous(factory, keyed):
    fake = FakeAnthropic(
        summary_response(section("Intro", 1), {"heading": "Bad", "points": ["x"], "slides": [99]}),
        summary_response(section("Second", 1)),
    )
    lecture_id, service = setup(factory, keyed, fake)
    job_id = start(factory, keyed, service, lecture_id, "summary")
    run_pending_jobs(factory, keyed)
    with factory() as db:
        row = db.scalars(select(LectureSummary)).one()
        assert [s["heading"] for s in row.sections] == ["Intro"]
    assert job_row(factory, job_id).payload["result"]["sections"] == 1

    # the cached group would be reused, so change the cache by asking again after clearing it
    with factory() as db:
        db.execute(delete(GenerationCache))
        db.commit()
    start(factory, keyed, service, lecture_id, "summary")
    run_pending_jobs(factory, keyed)
    with factory() as db:
        rows = list(db.scalars(select(LectureSummary)))
        assert len(rows) == 1
        assert [s["heading"] for s in rows[0].sections] == ["Second"]


def test_summary_with_no_sections_keeps_old(factory, keyed):
    fake = FakeAnthropic(summary_response(section("Keep", 1)), summary_response())
    lecture_id, service = setup(factory, keyed, fake)
    start(factory, keyed, service, lecture_id, "summary")
    run_pending_jobs(factory, keyed)
    with factory() as db:
        db.execute(delete(GenerationCache))
        db.commit()
    start(factory, keyed, service, lecture_id, "summary")
    run_pending_jobs(factory, keyed)
    with factory() as db:
        assert [s["heading"] for s in db.scalars(select(LectureSummary)).one().sections] == ["Keep"]


def test_stopping_error_after_sections_saves_them(factory, keyed):
    from tests.anthropic_fake import error_body

    fake = FakeAnthropic(
        summary_response(section("First", 1)), (401, error_body("authentication_error"))
    )
    lecture_id, service = setup(factory, keyed, fake, slides=30)
    job_id = start(factory, keyed, service, lecture_id, "summary")
    run_pending_jobs(factory, keyed)
    job = job_row(factory, job_id)
    assert job.status == "failed"
    assert "API key" in job.error
    with factory() as db:
        assert [s["heading"] for s in db.scalars(select(LectureSummary)).one().sections] == [
            "First"
        ]


def test_stop_requeues_and_resumes_from_cache(factory, keyed):
    fake = FakeAnthropic(cards_response(card(1)), cards_response(card(26)))
    lecture_id, service = setup(factory, keyed, fake, slides=30)
    deck_id = make_deck(factory, lecture_id)
    job_id = start_cards(factory, keyed, service, lecture_id, deck_id)

    run_pending_jobs(factory, keyed, should_stop=lambda: fake.calls >= 1)
    assert job_row(factory, job_id).status == "queued"
    assert len(cards_in(factory, deck_id)) == 1

    run_pending_jobs(factory, keyed)
    assert job_row(factory, job_id).status == "done"
    assert fake.calls == 2
    assert len(cards_in(factory, deck_id)) == 2


def test_lecture_deleted_midway_ends_quietly(factory, keyed):
    def delete_lecture(_body):
        with factory() as db:
            db.execute(delete(Lecture))
            db.commit()

    fake = FakeAnthropic(cards_response(card(1)), hook=delete_lecture)
    lecture_id, service = setup(factory, keyed, fake)
    deck_id = make_deck(factory, lecture_id)
    start_cards(factory, keyed, service, lecture_id, deck_id)
    assert run_pending_jobs(factory, keyed) == 1
    assert cards_in(factory, deck_id) == []
    assert count(factory, GenerationCache) == 1
    assert count(factory, Job) == 0


def test_job_running_blocks_any_second_job(factory, keyed):
    from app.services.slide_reading import start_reading

    fake = FakeAnthropic()
    lecture_id, service = setup(factory, keyed, fake)
    deck_id = make_deck(factory, lecture_id)
    start_cards(factory, keyed, service, lecture_id, deck_id)
    with factory() as db:
        user = ensure_local_user(db, keyed.user_monthly_budget_usd)
        lecture = db.get(Lecture, lecture_id)
        with pytest.raises(AppError) as exc:
            start_reading(db, keyed, service, user, lecture, None)
        assert exc.value.code == "job_running"
    with pytest.raises(AppError) as exc:
        start(factory, keyed, service, lecture_id, "quiz", {"count": 5})
    assert exc.value.code == "job_running"

import hashlib
import logging
import random
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai import pricing
from app.ai.errors import AiBadOutput, AiNotConfigured, AiRefused
from app.ai.runtime import get_ai_service
from app.ai.service import AnthropicService
from app.core.config import Settings
from app.core.errors import AppError, job_running
from app.generation.grounding import DropCounts, check_cards, check_quiz, check_summary
from app.generation.groups import SlideGroup, group_targets, make_groups
from app.generation.prompts import (
    CARDS_PROMPT_VERSION,
    GROUNDING_SYSTEM,
    QUIZ_PROMPT_VERSION,
    SUMMARY_PROMPT_VERSION,
    GenCards,
    GenQuiz,
    GenSummary,
    cards_messages,
    quiz_messages,
    summary_messages,
    system_blocks,
)
from app.jobs.errors import JobStopped
from app.jobs.queue import enqueue_job
from app.models import (
    Card,
    Deck,
    Job,
    Lecture,
    LectureSummary,
    Quiz,
    QuizQuestion,
    Slide,
    User,
)
from app.schemas.generation import GenerationEstimateOut, SummaryOut
from app.schemas.lecture import BudgetOut, Progress, ReadingJobOut
from app.services.slide_reading import _STOPPING, _end_job, _lecture_exists
from app.services.usage import (
    cache_get,
    cache_key,
    cache_put,
    check_budget,
    effective_budget,
)

logger = logging.getLogger(__name__)

GENERATION_MAX_TOKENS = 16000
GENERATION_TIMEOUT_S = 180.0
GENERATION_EFFORT = "high"
TYPICAL_OUTPUT_TOKENS = {"cards": 2500, "quiz": 2500, "summary": 4500}
PER_CALL_OVERHEAD_TOKENS = 450  # schema and message framing, as for slide reading


@dataclass(frozen=True)
class Kind:
    job_type: str
    operation: str
    prompt_version: str
    output: type[BaseModel]


KINDS: dict[str, Kind] = {
    "cards": Kind("generate_cards", "generate_cards", CARDS_PROMPT_VERSION, GenCards),
    "quiz": Kind("generate_quiz", "generate_quiz", QUIZ_PROMPT_VERSION, GenQuiz),
    "summary": Kind(
        "generate_summary", "generate_summary", SUMMARY_PROMPT_VERSION, GenSummary
    ),
}
_BY_JOB_TYPE = {k.job_type: name for name, k in KINDS.items()}


def _messages(kind: str, params: dict, target: int) -> list[dict]:
    if kind == "cards":
        return cards_messages(target, params["kinds"])
    if kind == "quiz":
        return quiz_messages(target)
    return summary_messages()


def _key_params(kind: str, params: dict, group: SlideGroup) -> dict:
    text = system_blocks(group)[1]["text"]
    out: dict = {
        "group": [group.first, group.last],
        "text": hashlib.sha256(text.encode()).hexdigest()[:16],
    }
    if kind == "cards":
        out.update(count=params["count"], kinds=params["kinds"])
    elif kind == "quiz":
        out["count"] = params["count"]
    return out


def _cache_key(lecture_sha256: str, model: str, kind: str, params: dict, group: SlideGroup):
    spec = KINDS[kind]
    return cache_key(
        lecture_sha256=lecture_sha256,
        op=spec.operation,
        params=_key_params(kind, params, group),
        prompt_version=spec.prompt_version,
        model=model,
    )


def _input_tokens(group: SlideGroup, messages: list[dict]) -> int:
    slides_text = system_blocks(group)[1]["text"]
    return (
        pricing.text_tokens(GROUNDING_SYSTEM + slides_text + messages[0]["content"])
        + PER_CALL_OVERHEAD_TOKENS
    )


def _slides(db: Session, lecture_id: int) -> list[Slide]:
    return list(
        db.scalars(select(Slide).where(Slide.lecture_id == lecture_id).order_by(Slide.number))
    )


@dataclass
class Plan:
    groups: list[SlideGroup]
    cached: list[bool]
    typical: Decimal
    worst: Decimal


def plan(
    db: Session, settings: Settings, user: User, lecture: Lecture, kind: str, params: dict
) -> Plan:
    groups = make_groups(_slides(db, lecture.id))
    targets = group_targets(groups, params.get("count", 1))
    model = settings.anthropic_model
    priced = pricing.price_for(model) is not None
    cached: list[bool] = []
    typical = worst = Decimal(0)
    for group, target in zip(groups, targets, strict=True):
        hit = cache_get(db, user.id, _cache_key(lecture.sha256, model, kind, params, group))
        if hit is not None:
            try:
                KINDS[kind].output.model_validate(hit)
            except ValidationError:
                hit = None  # an unreadable row will be paid for again
        cached.append(hit is not None)
        if hit is not None or not priced:
            continue
        tokens = _input_tokens(group, _messages(kind, params, target))
        typical += pricing.estimate_usd(model, tokens, TYPICAL_OUTPUT_TOKENS[kind])
        worst += pricing.estimate_usd(model, tokens, GENERATION_MAX_TOKENS)
    return Plan(groups, cached, typical, worst)


def job_out(job: Job | None) -> ReadingJobOut | None:
    if job is None:
        return None
    return ReadingJobOut(
        status=job.status,
        progress=Progress(done=job.progress_done, total=job.progress_total),
        error=job.error,
        result=(job.payload or {}).get("result"),
    )


def estimate(
    db: Session, settings: Settings, user: User, lecture: Lecture, kind: str, params: dict
) -> GenerationEstimateOut:
    p = plan(db, settings, user, lecture, kind, params)
    job = db.scalars(
        select(Job)
        .where(Job.lecture_id == lecture.id, Job.type == KINDS[kind].job_type)
        .order_by(Job.id.desc())
    ).first()
    budget = effective_budget(db, settings, user)
    return GenerationEstimateOut(
        groups=len(p.groups),
        cached_groups=sum(p.cached),
        estimated_cost_usd=p.typical,
        worst_case_cost_usd=p.worst,
        budget=BudgetOut(
            cap_usd=budget["cap"],
            spent_usd=budget["spent"],
            remaining_usd=budget["remaining"],
        ),
        job=job_out(job),
    )


def _bad_deck(message: str) -> AppError:
    return AppError(
        422, "validation_error", "Request validation failed", fields={"deck_id": message}
    )


def _check_deck_choice(
    db: Session, user: User, lecture: Lecture, deck_id: int | None, new_deck_name: str | None
) -> None:
    if (deck_id is None) == (new_deck_name is None):
        raise _bad_deck("Pick a deck or give a new deck name, not both.")
    if deck_id is not None:
        deck = db.scalars(
            select(Deck).where(Deck.id == deck_id, Deck.user_id == user.id)
        ).one_or_none()
        if deck is None or deck.subject_id != lecture.subject_id:
            raise _bad_deck("Pick a deck from this lecture's subject.")


def _resolve_deck(
    db: Session, user: User, lecture: Lecture, deck_id: int | None, new_deck_name: str | None
) -> int:
    if deck_id is not None:
        return deck_id
    assert new_deck_name is not None
    key = new_deck_name.casefold()
    deck = db.scalars(
        select(Deck).where(
            Deck.user_id == user.id, Deck.subject_id == lecture.subject_id, Deck.name_key == key
        )
    ).first()
    if deck is None:
        deck = Deck(
            user_id=user.id,
            subject_id=lecture.subject_id,
            name=new_deck_name,
            name_key=key,
        )
        db.add(deck)
        db.flush()
    return deck.id


def start_generation(
    db: Session,
    settings: Settings,
    ai: AnthropicService,
    user: User,
    lecture: Lecture,
    kind: str,
    params: dict,
    *,
    deck_id: int | None = None,
    new_deck_name: str | None = None,
) -> Job:
    if kind == "cards":
        _check_deck_choice(db, user, lecture, deck_id, new_deck_name)
    if lecture.status != "ready":
        raise AppError(409, "lecture_not_ready", "This lecture is still being processed.")
    busy = db.scalars(
        select(Job.id).where(Job.lecture_id == lecture.id, Job.status.in_(("queued", "running")))
    ).first()
    if busy is not None:
        raise job_running()
    if not ai.configured:
        raise AiNotConfigured()
    p = plan(db, settings, user, lecture, kind, params)
    if not p.groups:
        raise AppError(409, "nothing_to_generate", "This lecture has no slide text to work from.")
    check_budget(db, settings, user, p.worst)

    payload = dict(params)
    if kind == "cards":
        payload = {
            "deck_id": _resolve_deck(db, user, lecture, deck_id, new_deck_name),
            "count": params["count"],
            "kinds": params["kinds"],
        }
    job = enqueue_job(
        db,
        user_id=user.id,
        type=KINDS[kind].job_type,
        lecture_id=lecture.id,
        payload=payload,
    )
    job.progress_total = len(p.groups)
    db.commit()
    return job


def get_summary(db: Session, lecture: Lecture) -> SummaryOut:
    row = db.scalars(
        select(LectureSummary).where(LectureSummary.lecture_id == lecture.id)
    ).first()
    if row is None:
        raise AppError(404, "not_found", "No summary yet.")
    return SummaryOut(sections=row.sections, created_at=row.created_at)


def _fresh_result(kind: str, deck_id: int | None = None) -> dict:
    result: dict = {
        "added": 0,
        "weak": 0,
        "dropped": {"citation": 0, "cloze": 0, "duplicate": 0, "shape": 0, "unsupported": 0},
        "skipped_groups": 0,
    }
    if kind == "cards":
        result["deck_id"] = deck_id
    if kind == "quiz":
        result["quiz_id"] = None
    if kind == "summary":
        result["sections"] = 0
    return result


def _add_drops(result: dict, drops: DropCounts) -> None:
    for name in ("citation", "cloze", "duplicate", "shape", "unsupported"):
        result["dropped"][name] += getattr(drops, name)


def _save_progress(
    db: Session, job_id: int, base: dict, done: int | None, result: dict
) -> Job | None:
    job = db.get(Job, job_id, populate_existing=True)
    if job is None:
        return None
    if done is not None:
        job.progress_done = done
    job.payload = {**base, "result": result}
    return job


def _replace_summary(db: Session, user_id: int, lecture_id: int, sections: list[dict]) -> None:
    db.execute(delete(LectureSummary).where(LectureSummary.lecture_id == lecture_id))
    db.flush()
    db.add(LectureSummary(user_id=user_id, lecture_id=lecture_id, sections=sections))


def _insert_cards(
    db: Session, user_id: int, lecture_id: int, deck_id: int, group: SlideGroup,
    gen: GenCards, result: dict,
) -> None:
    existing = list(db.scalars(select(Card.front).where(Card.deck_id == deck_id)))
    drafts, drops = check_cards(gen, group, existing)
    for d in drafts:
        db.add(
            Card(
                user_id=user_id,
                deck_id=deck_id,
                lecture_id=lecture_id,
                source_slides=d.source_slides,
                type=d.type,
                front=d.front,
                back=d.back,
                status="draft",
                origin="ai",
                support=d.support,
            )
        )
    result["added"] += len(drafts)
    result["weak"] += sum(1 for d in drafts if d.support == "weak")
    _add_drops(result, drops)


def shuffle_options(stem: str, options: list[str], correct_index: int) -> tuple[list[str], int]:
    """Shuffle the same way for the same stem, so the answer is not always in one place."""
    rng = random.Random(int(hashlib.sha256(stem.encode()).hexdigest(), 16))
    order = list(range(len(options)))
    rng.shuffle(order)
    return [options[i] for i in order], order.index(correct_index)


def _insert_questions(
    db: Session, user_id: int, lecture_id: int, lecture_title: str, group: SlideGroup,
    gen: GenQuiz, result: dict,
) -> None:
    quiz_id = result["quiz_id"]
    stems: list[str] = []
    if quiz_id is not None:
        stems = list(db.scalars(select(QuizQuestion.stem).where(QuizQuestion.quiz_id == quiz_id)))
    drafts, drops = check_quiz(gen, group, stems)
    _add_drops(result, drops)
    if not drafts:
        return
    if quiz_id is None:
        n = db.scalar(select(func.count()).select_from(Quiz).where(Quiz.lecture_id == lecture_id))
        quiz = Quiz(user_id=user_id, lecture_id=lecture_id, title=f"{lecture_title} quiz {n + 1}")
        db.add(quiz)
        db.flush()
        quiz_id = result["quiz_id"] = quiz.id
    position = result["added"]
    for d in drafts:
        position += 1
        options, correct_index = shuffle_options(d.stem, d.options, d.correct_index)
        db.add(
            QuizQuestion(
                quiz_id=quiz_id,
                position=position,
                stem=d.stem,
                options=options,
                correct_index=correct_index,
                explanation=d.explanation,
                difficulty=d.difficulty,
                source_slides=d.source_slides,
            )
        )
    result["added"] += len(drafts)
    result["weak"] += sum(1 for d in drafts if d.support == "weak")


def generate_material(
    db: Session, settings: Settings, job: Job, should_stop: Callable[[], bool]
) -> None:
    job_id, lecture_id, user_id = job.id, job.lecture_id, job.user_id
    kind = _BY_JOB_TYPE[job.type]
    spec = KINDS[kind]
    base = dict(job.payload or {})
    base.pop("result", None)
    ai = get_ai_service()
    if ai is None:
        _end_job(db, job_id, "failed", AiNotConfigured().message)
        return
    lecture = db.get(Lecture, lecture_id) if lecture_id else None
    user = db.get(User, user_id)
    if lecture is None or user is None:
        return
    lecture_title, sha = lecture.title, lecture.sha256
    model = settings.anthropic_model
    deck_id: int | None = base.get("deck_id")
    if deck_id is not None and db.get(Deck, deck_id) is None:
        _end_job(db, job_id, "failed", "That deck was deleted.")
        return

    groups = make_groups(_slides(db, lecture_id))
    targets = group_targets(groups, base.get("count", 1))
    result = _fresh_result(kind, deck_id)
    sections: list[dict] = []

    if kind == "quiz":
        # A stopped run that is resumed starts the quiz again; the cache makes that free.
        old = (job.payload or {}).get("result") or {}
        if old.get("quiz_id") is not None:
            db.execute(delete(Quiz).where(Quiz.id == old["quiz_id"]))
    job.progress_total = len(groups)
    job.progress_done = 0
    db.commit()

    def finish(status: str, error: str | None = None) -> None:
        if kind == "summary" and sections and _lecture_exists(db, lecture_id):
            _replace_summary(db, user_id, lecture_id, sections)
            result["sections"] = len(sections)
            result["added"] = len(sections)
            _save_progress(db, job_id, base, None, result)
            db.commit()
        _end_job(db, job_id, status, error)

    for done, (group, target) in enumerate(zip(groups, targets, strict=True), 1):
        key = _cache_key(sha, model, kind, base, group)
        gen: BaseModel | None = None
        hit = cache_get(db, user_id, key)
        stale = False
        if hit is not None:
            try:
                gen = spec.output.model_validate(hit)
            except ValidationError:
                stale = True
        if gen is None:
            messages = _messages(kind, base, target)
            estimated = _input_tokens(group, messages)
            db.commit()  # parse needs a session with no pending writes
            try:
                gen = ai.parse(
                    db,
                    user=user,
                    operation=spec.operation,
                    lecture_id=lecture_id,
                    system=system_blocks(group),
                    messages=messages,
                    output_format=spec.output,
                    max_tokens=GENERATION_MAX_TOKENS,
                    effort=GENERATION_EFFORT,
                    estimated_input_tokens=estimated,
                    timeout_s=GENERATION_TIMEOUT_S,
                    cache_prefix=False,
                )
            except _STOPPING as exc:
                db.rollback()
                finish("failed", exc.message)
                return
            except (AiRefused, AiBadOutput):
                db.rollback()
                result["skipped_groups"] += 1
            else:
                cache_put(
                    db, user_id=user_id, key=key, operation=spec.operation,
                    result=gen.model_dump(), replace=stale,
                )
                db.commit()  # the paid-for answer is kept even if what follows fails

        try:
            if gen is not None:
                if not _lecture_exists(db, lecture_id):
                    return
                if isinstance(gen, GenCards):
                    assert deck_id is not None
                    _insert_cards(db, user_id, lecture_id, deck_id, group, gen, result)
                elif isinstance(gen, GenQuiz):
                    _insert_questions(db, user_id, lecture_id, lecture_title, group, gen, result)
                elif isinstance(gen, GenSummary):
                    sections.extend(check_summary(gen, group))
                    result["sections"] = len(sections)
                    result["added"] = len(sections)

            if _save_progress(db, job_id, base, done, result) is None:
                return
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            if not _lecture_exists(db, lecture_id):
                return
            if deck_id is not None and db.get(Deck, deck_id) is None:
                _end_job(db, job_id, "failed", "That deck was deleted.")
                return
            raise
        if done < len(groups):
            if should_stop():
                raise JobStopped
            if not _lecture_exists(db, lecture_id):
                return

    finish("done")

import logging
import struct
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai import pricing
from app.ai.errors import (
    AiAuthFailed,
    AiBadOutput,
    AiNotConfigured,
    AiRefused,
    AiUnavailable,
    BudgetReached,
    PromptTooLarge,
    RateLimited,
)
from app.ai.prompts import (
    PROMPT_VERSION,
    SLIDE_VISION_SYSTEM,
    SlideReading,
    slide_vision_messages,
)
from app.ai.service import AnthropicService
from app.core.config import Settings
from app.core.errors import AppError
from app.db import utcnow
from app.jobs.errors import JobStopped
from app.jobs.queue import enqueue_job
from app.models import Job, Lecture, Slide, User
from app.schemas.lecture import BudgetOut, Progress, ReadingJobOut, ReadingOut
from app.services.storage import lecture_dir, slide_image_path
from app.services.usage import (
    cache_get,
    cache_key,
    cache_put,
    check_budget,
    month_bounds,
    spent_usd,
)

logger = logging.getLogger(__name__)

VISION_MAX_TOKENS = 4000
VISION_EFFORT = "low"
TYPICAL_OUTPUT_TOKENS = 600
READ_JOB = "read_slides"
OPERATION = "slide_vision"
_FALLBACK_SIZE = (1280, 720)

# Failures that end the whole job rather than one slide.
_STOPPING = (
    AiNotConfigured,
    AiAuthFailed,
    BudgetReached,
    RateLimited,
    AiUnavailable,
    PromptTooLarge,
)

_ai: AnthropicService | None = None


def set_ai_service(service: AnthropicService | None) -> None:
    """Job handlers don't get the request, so the lifespan hands them the service."""
    global _ai
    _ai = service


def reading_cache_key(lecture: Lecture, number: int, model: str) -> str:
    return cache_key(
        lecture_sha256=lecture.sha256,
        op=OPERATION,
        params={"slide": number},
        prompt_version=PROMPT_VERSION,
        model=model,
    )


def _png_size(png_path: Path) -> tuple[int, int]:
    try:
        with png_path.open("rb") as f:
            header = f.read(24)
        if header[:8] == b"\x89PNG\r\n\x1a\n" and len(header) == 24:
            width, height = struct.unpack(">II", header[16:24])
            if width and height:
                return width, height
    except OSError:
        pass
    return _FALLBACK_SIZE


def estimate_slide_input_tokens(png_path: Path, extracted_text: str) -> int:
    width, height = _png_size(png_path)
    return (
        pricing.image_tokens(width, height)
        + pricing.text_tokens(SLIDE_VISION_SYSTEM + extracted_text)
        + 50
    )


@dataclass
class ReadingState:
    configured: bool
    flagged: int
    read: int
    unread_numbers: list[int]
    estimated_usd: Decimal
    worst_case_usd: Decimal
    budget: dict[str, Decimal]
    job: Job | None


def _directory(settings: Settings, lecture: Lecture) -> Path:
    return lecture_dir(settings.uploads_dir, lecture.user_id, lecture.storage_key)


def _costs(
    db: Session, settings: Settings, user: User, lecture: Lecture, slides: list[Slide]
) -> tuple[Decimal, Decimal]:
    """(typical, worst case) USD for these slides; slides already cached cost nothing."""
    model = settings.anthropic_model
    if pricing.price_for(model) is None:
        return Decimal(0), Decimal(0)
    directory = _directory(settings, lecture)
    typical = worst = Decimal(0)
    for slide in slides:
        if cache_get(db, user.id, reading_cache_key(lecture, slide.number, model)):
            continue
        tokens = estimate_slide_input_tokens(
            slide_image_path(directory, slide.number, "full"), slide.text
        )
        typical += pricing.estimate_usd(model, tokens, TYPICAL_OUTPUT_TOKENS)
        worst += pricing.estimate_usd(model, tokens, VISION_MAX_TOKENS)
    return typical, worst


def _budget(db: Session, settings: Settings, user: User) -> dict[str, Decimal]:
    since, until = month_bounds(utcnow())
    cap = Decimal(str(settings.app_monthly_budget_usd))
    spent = spent_usd(db, since=since, until=until)
    if not user.is_local:
        user_cap = Decimal(str(user.monthly_budget_usd))
        user_spent = spent_usd(db, since=since, until=until, user_id=user.id)
        if user_cap - user_spent < cap - spent:
            cap, spent = user_cap, user_spent
    return {"cap": cap, "spent": spent, "remaining": max(cap - spent, Decimal(0))}


def _slides(db: Session, lecture: Lecture) -> list[Slide]:
    return list(
        db.scalars(
            select(Slide).where(Slide.lecture_id == lecture.id).order_by(Slide.number)
        )
    )


def reading_state(
    db: Session, settings: Settings, ai: AnthropicService, user: User, lecture: Lecture
) -> ReadingState:
    slides = _slides(db, lecture)
    unread = [s for s in slides if s.needs_vision and s.vision_text is None and s.has_image]
    typical, worst = _costs(db, settings, user, lecture, unread)
    job = db.scalars(
        select(Job)
        .where(Job.lecture_id == lecture.id, Job.type == READ_JOB)
        .order_by(Job.id.desc())
    ).first()
    return ReadingState(
        configured=ai.configured,
        flagged=sum(1 for s in slides if s.needs_vision),
        read=sum(1 for s in slides if s.vision_text is not None),
        unread_numbers=[s.number for s in unread],
        estimated_usd=typical,
        worst_case_usd=worst,
        budget=_budget(db, settings, user),
        job=job,
    )


def reading_out(state: ReadingState) -> ReadingOut:
    job = state.job
    return ReadingOut(
        configured=state.configured,
        flagged=state.flagged,
        read=state.read,
        unread=len(state.unread_numbers),
        estimated_cost_usd=state.estimated_usd,
        worst_case_cost_usd=state.worst_case_usd,
        budget=BudgetOut(
            cap_usd=state.budget["cap"],
            spent_usd=state.budget["spent"],
            remaining_usd=state.budget["remaining"],
        ),
        job=None
        if job is None
        else ReadingJobOut(
            status=job.status,
            progress=Progress(done=job.progress_done, total=job.progress_total),
            error=job.error,
        ),
    )


def start_reading(
    db: Session,
    settings: Settings,
    ai: AnthropicService,
    user: User,
    lecture: Lecture,
    numbers: list[int] | None,
) -> Job:
    if lecture.status != "ready":
        raise AppError(409, "lecture_not_ready", "This lecture is still being processed.")
    busy = db.scalars(
        select(Job.id).where(
            Job.lecture_id == lecture.id,
            Job.type == READ_JOB,
            Job.status.in_(("queued", "running")),
        )
    ).first()
    if busy is not None:
        raise AppError(409, "job_running", "This lecture already has work in progress.")
    if not ai.configured:
        raise AiNotConfigured()

    slides = _slides(db, lecture)
    by_number = {s.number: s for s in slides}
    if numbers is None:
        chosen = [s for s in slides if s.needs_vision and s.has_image]
    else:
        bad = sorted({n for n in numbers if n not in by_number or not by_number[n].has_image})
        if bad:
            raise AppError(
                422,
                "validation_error",
                "Request validation failed",
                fields={
                    "slides": "Unknown slides or slides without a picture: "
                    + ", ".join(str(n) for n in bad)
                },
            )
        chosen = [by_number[n] for n in sorted(set(numbers))]
    chosen = [s for s in chosen if s.vision_text is None]
    if not chosen:
        raise AppError(409, "nothing_to_read", "There are no slides left to read.")

    _, worst = _costs(db, settings, user, lecture, chosen)
    check_budget(db, settings, user, worst)

    job = enqueue_job(
        db,
        user_id=user.id,
        type=READ_JOB,
        lecture_id=lecture.id,
        payload={"slides": [s.number for s in chosen]},
    )
    job.progress_total = len(chosen)
    db.commit()
    return job


def _lecture_exists(db: Session, lecture_id: int) -> bool:
    return db.scalar(select(Lecture.id).where(Lecture.id == lecture_id)) is not None


def _end_job(db: Session, job_id: int, status: str, error: str | None = None) -> None:
    db.rollback()
    job = db.get(Job, job_id, populate_existing=True)
    if job is None:
        return
    job.status = status
    job.error = error
    job.finished_at = utcnow()
    db.commit()


def read_slides(
    db: Session, settings: Settings, job: Job, should_stop: Callable[[], bool]
) -> None:
    job_id, lecture_id, user_id = job.id, job.lecture_id, job.user_id
    numbers: list[int] = list((job.payload or {}).get("slides", []))
    ai = _ai
    if ai is None:
        _end_job(db, job_id, "failed", AiNotConfigured().message)
        return
    lecture = db.get(Lecture, lecture_id) if lecture_id else None
    user = db.get(User, user_id)
    if lecture is None or user is None:
        return
    model = settings.anthropic_model
    directory = _directory(settings, lecture)
    job.progress_total = len(numbers)
    job.progress_done = 0
    db.commit()

    for done, number in enumerate(numbers, 1):
        slide = db.scalars(
            select(Slide)
            .where(Slide.lecture_id == lecture_id, Slide.number == number)
            .execution_options(populate_existing=True)
        ).first()
        if slide is None:
            if not _lecture_exists(db, lecture_id):
                return
        elif slide.vision_text is None:
            key = reading_cache_key(lecture, number, model)
            hit = cache_get(db, user_id, key)
            if hit is not None:
                slide.vision_text = hit["text"]
                slide.vision_description = hit["description"]
                slide.vision_error = None
            else:
                image = slide_image_path(directory, number, "full")
                try:
                    png = image.read_bytes()
                except OSError:
                    slide.vision_error = "This slide's picture couldn't be found."
                    png = None
                if png is not None:
                    text = slide.text
                    estimated = estimate_slide_input_tokens(image, text)
                    db.commit()  # parse needs a session with no pending writes
                    try:
                        reading = ai.parse(
                            db,
                            user=user,
                            operation=OPERATION,
                            lecture_id=lecture_id,
                            system=SLIDE_VISION_SYSTEM,
                            messages=slide_vision_messages(png, text),
                            output_format=SlideReading,
                            max_tokens=VISION_MAX_TOKENS,
                            effort=VISION_EFFORT,
                            estimated_input_tokens=estimated,
                        )
                    except _STOPPING as exc:
                        _end_job(db, job_id, "failed", exc.message)
                        return
                    except (AiRefused, AiBadOutput) as exc:
                        db.rollback()
                        slide = db.scalars(
                            select(Slide)
                            .where(Slide.lecture_id == lecture_id, Slide.number == number)
                            .execution_options(populate_existing=True)
                        ).first()
                        if slide is not None:
                            slide.vision_error = exc.message
                    else:
                        result = {"text": reading.text, "description": reading.description}
                        cache_put(
                            db, user_id=user_id, key=key, operation=OPERATION, result=result
                        )
                        if not _lecture_exists(db, lecture_id):
                            db.commit()  # keep the paid-for result in the cache
                            return
                        slide.vision_text = reading.text
                        slide.vision_description = reading.description
                        slide.vision_error = None
        job.progress_done = done
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            if not _lecture_exists(db, lecture_id):
                return
            raise
        if done < len(numbers):
            if should_stop():
                raise JobStopped
            if not _lecture_exists(db, lecture_id):
                return

    _end_job(db, job_id, "done")

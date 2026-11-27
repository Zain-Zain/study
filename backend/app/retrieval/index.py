import re
import threading

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.generation.groups import slide_generation_text
from app.models import Chunk, Lecture, Slide, User
from app.retrieval.embed import embed

MAX_CHARS = 1500
_lock = threading.Lock()
_attempted: set[int] = set()  # shortcut: per-process memory, a restart retries


def chunk_text(text: str) -> list[str]:
    """Split on blank lines, pack paragraphs up to MAX_CHARS, hard-split anything longer."""
    pieces: list[str] = []
    current = ""
    for para in (p.strip() for p in re.split(r"\n\s*\n", text)):
        if not para:
            continue
        if current and len(current) + 2 + len(para) <= MAX_CHARS:
            current += "\n\n" + para
            continue
        if current:
            pieces.append(current)
        while len(para) > MAX_CHARS:
            pieces.append(para[:MAX_CHARS])
            para = para[MAX_CHARS:]
        current = para
    if current:
        pieces.append(current)
    return pieces


def reindex_lecture(db: Session, lecture_id: int) -> int:
    with _lock:
        _attempted.discard(lecture_id)
        lecture = db.get(Lecture, lecture_id)
        rows: list[tuple[int, int, str]] = []
        if lecture is not None:
            slides = db.scalars(
                select(Slide).where(Slide.lecture_id == lecture_id).order_by(Slide.number)
            )
            for slide in slides:
                for position, piece in enumerate(chunk_text(slide_generation_text(slide))):
                    rows.append((slide.number, position, piece))
        # Embed before touching the table so the SQLite write lock is held only briefly.
        vectors = embed([text for _, _, text in rows])
        db.execute(delete(Chunk).where(Chunk.lecture_id == lecture_id))
        if lecture is not None:
            db.add_all(
                Chunk(
                    user_id=lecture.user_id, lecture_id=lecture_id, slide_number=number,
                    position=position, text=text, embedding=vector,
                )
                for (number, position, text), vector in zip(rows, vectors, strict=True)
            )
        db.commit()
        return len(rows)


def ensure_indexed(db: Session, user: User) -> None:
    """Backfill: lectures that finished before indexing existed have no chunks yet."""
    has_chunks = select(Chunk.lecture_id).where(Chunk.user_id == user.id)
    ids = db.scalars(
        select(Lecture.id).where(
            Lecture.user_id == user.id, Lecture.status == "ready", Lecture.id.not_in(has_chunks)
        )
    ).all()
    for lecture_id in ids:
        if lecture_id in _attempted:  # already tried this process (maybe 0 chunks): don't redo per ask
            continue
        reindex_lecture(db, lecture_id)
        _attempted.add(lecture_id)

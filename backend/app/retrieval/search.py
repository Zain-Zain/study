import logging
import re
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models import Chunk, Lecture, User
from app.retrieval.embed import embed

logger = logging.getLogger(__name__)

TOP_K = 8
CANDIDATES = 30
RRF_K = 60


@dataclass(frozen=True)
class Hit:
    chunk_id: int
    lecture_id: int
    lecture_title: str
    slide: int
    text: str
    score: float


def fts_query(query: str) -> str:
    tokens = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) >= 2]
    return " OR ".join(f'"{t}"' for t in tokens)


def rrf(rankings: list[list[int]]) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, 1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


def _scope(user: User, subject_id: int | None, lecture_id: int | None):
    conditions = [Chunk.user_id == user.id]
    if lecture_id is not None:
        conditions.append(Chunk.lecture_id == lecture_id)
    if subject_id is not None:
        conditions.append(Chunk.lecture_id.in_(select(Lecture.id).where(Lecture.subject_id == subject_id)))
    return conditions


def _keyword_ids(db: Session, user, match: str, subject_id, lecture_id) -> list[int]:
    if not match:
        return []
    if db.get_bind().dialect.name == "postgresql":
        rows = db.execute(
            text(
                "SELECT c.id FROM chunks c, to_tsquery('english', :q) tq"
                " WHERE c.tsv @@ tq AND c.user_id = :u"
                " AND (CAST(:lec AS integer) IS NULL OR c.lecture_id = :lec)"
                " AND (CAST(:sub AS integer) IS NULL OR c.lecture_id IN"
                " (SELECT id FROM lectures WHERE subject_id = :sub))"
                " ORDER BY ts_rank(c.tsv, tq) DESC, c.id LIMIT :n"
            ),
            {"q": match.replace('"', "").replace(" OR ", " | "), "u": user.id, "lec": lecture_id, "sub": subject_id, "n": CANDIDATES},
        )
        return [r[0] for r in rows]
    rows = db.execute(
        text(
            "SELECT c.id FROM chunks_fts JOIN chunks c ON c.id = chunks_fts.rowid"
            " WHERE chunks_fts MATCH :q AND c.user_id = :u"
            " AND (:lec IS NULL OR c.lecture_id = :lec)"
            " AND (:sub IS NULL OR c.lecture_id IN (SELECT id FROM lectures WHERE subject_id = :sub))"
            " ORDER BY bm25(chunks_fts) LIMIT :n"
        ),
        {"q": match, "u": user.id, "lec": lecture_id, "sub": subject_id, "n": CANDIDATES},
    )
    return [r[0] for r in rows]


def _vector_ids(db: Session, user, query: str, subject_id, lecture_id) -> list[int]:
    (blob,) = embed([query])
    if blob is None:
        return []
    q = np.frombuffer(blob, dtype=np.float32)
    rows = db.execute(
        select(Chunk.id, Chunk.embedding).where(
            *_scope(user, subject_id, lecture_id), Chunk.embedding.is_not(None)
        )
    ).all()
    scored = []
    for chunk_id, raw in rows:
        v = np.frombuffer(raw, dtype=np.float32)
        if v.shape != q.shape:
            continue
        denom = float(np.linalg.norm(q) * np.linalg.norm(v))
        scored.append((float(q @ v) / denom if denom else 0.0, chunk_id))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [chunk_id for _, chunk_id in scored[:CANDIDATES]]


def search(
    db: Session,
    user: User,
    query: str,
    *,
    subject_id: int | None = None,
    lecture_id: int | None = None,
    k: int = TOP_K,
) -> list[Hit]:
    keyword = _keyword_ids(db, user, fts_query(query), subject_id, lecture_id)
    vector = _vector_ids(db, user, query, subject_id, lecture_id)
    merged = rrf([keyword, vector])[:k]
    if not merged:
        return []
    rows = {
        c.id: (c, title)
        for c, title in db.execute(
            select(Chunk, Lecture.title)
            .join(Lecture, Lecture.id == Chunk.lecture_id)
            .where(Chunk.id.in_([i for i, _ in merged]))
        )
    }
    return [
        Hit(i, rows[i][0].lecture_id, rows[i][1], rows[i][0].slide_number, rows[i][0].text, score)
        for i, score in merged
    ]

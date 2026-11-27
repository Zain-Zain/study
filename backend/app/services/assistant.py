import re
from collections.abc import Iterator
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.ai import pricing
from app.ai.service import AnthropicService
from app.assistant.prompts import ASSISTANT_SYSTEM
from app.core.errors import AppError
from app.models import Chunk, Conversation, Lecture, Message, Subject, User
from app.retrieval.index import ensure_indexed
from app.retrieval.search import Hit, _scope, search
from app.services.common import get_owned

ASSISTANT_MAX_TOKENS = 2000
ASSISTANT_EFFORT = "low"
ASSISTANT_TIMEOUT_S = 60.0
HISTORY_MESSAGES = 6


def create_conversation(db: Session, user: User, title: str, subject_id, lecture_id) -> Conversation:
    if subject_id is not None:
        get_owned(db, Subject, subject_id, user, message="Subject not found")
    if lecture_id is not None:
        get_owned(db, Lecture, lecture_id, user, message="Lecture not found")
    conv = Conversation(user_id=user.id, title=title, subject_id=subject_id, lecture_id=lecture_id)
    db.add(conv)
    db.commit()
    return conv


def get_conversation(db: Session, user: User, conversation_id: int) -> Conversation:
    return get_owned(db, Conversation, conversation_id, user, message="Conversation not found")


def list_conversations(db: Session, user: User) -> list[Conversation]:
    return list(db.scalars(
        select(Conversation).where(Conversation.user_id == user.id)
        .order_by(Conversation.created_at.desc(), Conversation.id.desc())
    ))


def list_messages(db: Session, conv: Conversation) -> list[Message]:
    return list(db.scalars(
        select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)
    ))


def delete_conversation(db: Session, conv: Conversation) -> None:
    db.execute(delete(Message).where(Message.conversation_id == conv.id))
    db.delete(conv)
    db.commit()


def _source(n: int, hit: Hit) -> dict:
    return {"n": n, "lecture_id": hit.lecture_id, "lecture_title": hit.lecture_title,
            "slide": hit.slide}


def clean_citations(text: str, hits: list[Hit]) -> tuple[str, list[dict], list[int]]:
    """Drop `[S<n>]` markers outside 1..len(hits); return the text, valid citations, removed ns."""
    removed: list[int] = []
    cited: list[int] = []

    def sub(m: re.Match) -> str:
        n = int(m.group(1))
        if 1 <= n <= len(hits):
            if n not in cited:
                cited.append(n)
            return m.group(0)
        if n not in removed:
            removed.append(n)
        return ""

    cleaned = re.sub(r"\[S(\d+)\]", sub, text)
    return cleaned, [_source(n, hits[n - 1]) for n in cited], sorted(removed)


def _history(messages: list[Message]) -> list[dict]:
    """The API needs the first turn to be the user's and roles to alternate."""
    out: list[dict] = []
    for m in messages:
        if not out and m.role != "user":
            continue
        if out and out[-1]["role"] == m.role:
            out[-1]["content"] += "\n\n" + m.content
        else:
            out.append({"role": m.role, "content": m.content})
    return out


@dataclass
class Answer:
    sources: list[dict]
    hits: list[Hit]
    stream: Iterator[str]


def start_answer(
    db: Session, ai: AnthropicService, user: User, conv: Conversation,
    question: str,
) -> Answer:
    """Every check that can fail runs here, before anything is stored or streamed."""
    ensure_indexed(db, user)
    scope = _scope(user, conv.subject_id, conv.lecture_id)
    if not db.scalar(select(func.count()).select_from(Chunk).where(*scope)):
        raise AppError(409, "nothing_to_search", "There are no processed lectures to search yet.")
    hits = search(db, user, question, subject_id=conv.subject_id, lecture_id=conv.lecture_id)
    history = _history(list_messages(db, conv)[-HISTORY_MESSAGES:])
    sources = "\n\n".join(
        f"[S{n}] {h.lecture_title}, slide {h.slide}\n{h.text}" for n, h in enumerate(hits, 1)
    )
    prompt = f"Sources:\n{sources or '(none found)'}\n\nQuestion: {question}"
    messages = [*history, {"role": "user", "content": prompt}]
    est = pricing.text_tokens(
        ASSISTANT_SYSTEM + prompt + "".join(m["content"] for m in history)
    ) + 450
    stream = ai.stream_text(
        db, user=user, operation="assistant", lecture_id=None, system=ASSISTANT_SYSTEM,
        messages=messages, max_tokens=ASSISTANT_MAX_TOKENS, effort=ASSISTANT_EFFORT,
        estimated_input_tokens=est, timeout_s=ASSISTANT_TIMEOUT_S,
    )
    if not conv.title:
        conv.title = question[:60]
    db.add(Message(conversation_id=conv.id, role="user", content=question))
    db.commit()
    return Answer([_source(n, h) for n, h in enumerate(hits, 1)], hits, stream)


def finish_answer(db: Session, conv_id: int, text: str, hits: list[Hit]) -> tuple[int, list, list]:
    cleaned, citations, removed = clean_citations(text, hits)
    msg = Message(conversation_id=conv_id, role="assistant", content=cleaned, citations=citations)
    db.add(msg)
    db.commit()
    return msg.id, citations, removed

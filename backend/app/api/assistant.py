import json
import logging

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.ai.errors import AiError
from app.ai.service import AnthropicService
from app.deps import get_ai, get_current_user, get_db
from app.models import User
from app.schemas.assistant import (
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    MessageCreate,
)
from app.services import assistant as service

log = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["assistant"])


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.post("/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create(
    body: ConversationCreate,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.create_conversation(db, user, body.title, body.subject_id, body.lecture_id)


@router.get("/conversations", response_model=list[ConversationOut])
def list_all(
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.list_conversations(db, user)


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_one(
    conversation_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    conv = service.get_conversation(db, user, conversation_id)
    return {**ConversationOut.model_validate(conv).model_dump(),
            "messages": service.list_messages(db, conv)}


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(
    conversation_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    service.delete_conversation(db, service.get_conversation(db, user, conversation_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/conversations/{conversation_id}/messages")
def ask(
    conversation_id: int,
    body: MessageCreate,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
    ai: AnthropicService = Depends(get_ai),  # noqa: B008
):
    conv = service.get_conversation(db, user, conversation_id)
    answer = service.start_answer(db, ai, user, conv, body.content)
    factory = request.app.state.session_factory

    def events():
        yield _sse("sources", {"sources": answer.sources})
        parts: list[str] = []
        try:
            for piece in answer.stream:
                parts.append(piece)
                yield _sse("delta", {"text": piece})
            # The request session may be closed by now; store on a fresh one.
            with factory() as fresh:
                message_id, citations, removed = service.finish_answer(
                    fresh, conv.id, "".join(parts), answer.hits
                )
            yield _sse("done", {"message_id": message_id, "citations": citations,
                                "removed": removed})
        except AiError as exc:
            yield _sse("error", {"code": exc.code, "message": exc.message})
        except Exception:
            log.exception("assistant answer failed")
            yield _sse("error", {"code": "internal_error", "message": "Something went wrong. Try again."})
        finally:
            answer.stream.close()  # books usage now if the client disconnected

    return StreamingResponse(events(), media_type="text/event-stream")

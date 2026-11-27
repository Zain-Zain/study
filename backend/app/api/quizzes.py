from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.deps import get_current_user, get_db
from app.models import User
from app.schemas.generation import AnswerBody, AnswerOut, QuizListOut, QuizOut
from app.services import quizzes as service

router = APIRouter(tags=["quizzes"])


@router.get("/quizzes", response_model=list[QuizListOut])
def list_quizzes(
    lecture_id: int | None = None,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.list_quizzes(db, user, lecture_id)


@router.get("/quizzes/{quiz_id}", response_model=QuizOut)
def get_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.quiz_out(db, user, service.get_quiz(db, user, quiz_id))


@router.post("/quizzes/{quiz_id}/questions/{question_id}/answer", response_model=AnswerOut)
def answer(
    quiz_id: int,
    question_id: int,
    body: AnswerBody,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    return service.answer_question(db, user, quiz_id, question_id, body.chosen_index)


@router.delete("/quizzes/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quiz(
    quiz_id: int,
    db: Session = Depends(get_db),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
):
    service.delete_quiz(db, user, quiz_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

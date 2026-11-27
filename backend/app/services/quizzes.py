from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models import Lecture, Quiz, QuizAttempt, QuizQuestion, User
from app.schemas.generation import (
    AnswerOut,
    LastScore,
    QuestionOut,
    QuizListOut,
    QuizOut,
)
from app.services.common import get_owned


def get_quiz(db: Session, user: User, quiz_id: int) -> Quiz:
    return get_owned(db, Quiz, quiz_id, user, message="Quiz not found.")


def _titles(db: Session, lecture_ids: set[int]) -> dict[int, str]:
    if not lecture_ids:
        return {}
    rows = db.execute(select(Lecture.id, Lecture.title).where(Lecture.id.in_(lecture_ids)))
    return {i: t for i, t in rows}


def _latest_correct(db: Session, user: User, question_ids: list[int]) -> dict[int, bool]:
    if not question_ids:
        return {}
    rows = db.execute(
        select(QuizAttempt.question_id, QuizAttempt.correct)
        .where(QuizAttempt.user_id == user.id, QuizAttempt.question_id.in_(question_ids))
        .order_by(QuizAttempt.id)
    )
    latest: dict[int, bool] = {}
    for question_id, correct in rows:
        latest[question_id] = correct  # later rows overwrite earlier ones
    return latest


def list_quizzes(db: Session, user: User, lecture_id: int | None) -> list[QuizListOut]:
    query = select(Quiz).where(Quiz.user_id == user.id).order_by(Quiz.id.desc())
    if lecture_id is not None:
        query = query.where(Quiz.lecture_id == lecture_id)
    quizzes = list(db.scalars(query))
    titles = _titles(db, {q.lecture_id for q in quizzes})
    by_quiz: dict[int, list[int]] = {q.id: [] for q in quizzes}
    if quizzes:
        for quiz_id, question_id in db.execute(
            select(QuizQuestion.quiz_id, QuizQuestion.id).where(
                QuizQuestion.quiz_id.in_(by_quiz)
            )
        ):
            by_quiz[quiz_id].append(question_id)
    latest = _latest_correct(db, user, [i for ids in by_quiz.values() for i in ids])
    out = []
    for quiz in quizzes:
        ids = by_quiz[quiz.id]
        score = None
        if ids and all(i in latest for i in ids):
            score = LastScore(correct=sum(1 for i in ids if latest[i]), total=len(ids))
        out.append(
            QuizListOut(
                id=quiz.id,
                lecture_id=quiz.lecture_id,
                lecture_title=titles.get(quiz.lecture_id, ""),
                title=quiz.title,
                question_count=len(ids),
                last_score=score,
                created_at=quiz.created_at,
            )
        )
    return out


def quiz_out(db: Session, user: User, quiz: Quiz) -> QuizOut:
    questions = db.scalars(
        select(QuizQuestion)
        .where(QuizQuestion.quiz_id == quiz.id)
        .order_by(QuizQuestion.position)
    )
    return QuizOut(
        id=quiz.id,
        lecture_id=quiz.lecture_id,
        lecture_title=_titles(db, {quiz.lecture_id}).get(quiz.lecture_id, ""),
        title=quiz.title,
        questions=[
            QuestionOut(
                id=q.id,
                position=q.position,
                stem=q.stem,
                options=q.options,
                difficulty=q.difficulty,
                source_slides=q.source_slides,
            )
            for q in questions
        ],
    )


def answer_question(
    db: Session, user: User, quiz_id: int, question_id: int, chosen_index: int
) -> AnswerOut:
    quiz = get_quiz(db, user, quiz_id)
    question = db.scalars(
        select(QuizQuestion).where(
            QuizQuestion.id == question_id, QuizQuestion.quiz_id == quiz.id
        )
    ).one_or_none()
    if question is None:
        raise AppError(404, "not_found", "Question not found.")
    correct = chosen_index == question.correct_index
    db.add(
        QuizAttempt(
            user_id=user.id,
            question_id=question.id,
            chosen_index=chosen_index,
            correct=correct,
        )
    )
    db.commit()
    return AnswerOut(
        correct=correct,
        correct_index=question.correct_index,
        explanation=question.explanation,
        source_slides=question.source_slides,
    )


def delete_quiz(db: Session, user: User, quiz_id: int) -> None:
    db.delete(get_quiz(db, user, quiz_id))
    db.commit()

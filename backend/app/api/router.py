from fastapi import APIRouter

from app.api import (
    assistant,
    auth,
    dashboard,
    decks,
    generation,
    health,
    lectures,
    quizzes,
    study,
    subjects,
    usage,
)

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(subjects.router)
api_router.include_router(lectures.router)
api_router.include_router(usage.router)
api_router.include_router(decks.router)
api_router.include_router(generation.router)
api_router.include_router(quizzes.router)
api_router.include_router(study.router)
api_router.include_router(dashboard.router)
api_router.include_router(assistant.router)

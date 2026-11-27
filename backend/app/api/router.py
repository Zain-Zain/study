from fastapi import APIRouter

from app.api import decks, health, lectures, subjects, usage

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(subjects.router)
api_router.include_router(lectures.router)
api_router.include_router(usage.router)
api_router.include_router(decks.router)

from fastapi import APIRouter

from app.api import health, lectures, subjects

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)
api_router.include_router(subjects.router)
api_router.include_router(lectures.router)

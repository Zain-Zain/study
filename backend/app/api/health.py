from fastapi import APIRouter, Request
from sqlalchemy import text

from app.core.errors import AppError

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict:
    settings = request.app.state.settings
    try:
        with request.app.state.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        raise AppError(503, "database_unavailable", "Database is unavailable") from exc
    return {
        "status": "ok",
        "database": "ok",
        "ai": {
            "configured": settings.anthropic_api_key is not None,
            "model": settings.anthropic_model,
        },
    }

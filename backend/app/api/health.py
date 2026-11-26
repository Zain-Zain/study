from fastapi import APIRouter, Depends, Request
from sqlalchemy import text

from app.core.config import Settings
from app.core.errors import AppError
from app.deps import get_app_settings

router = APIRouter()


@router.get("/health")
def health(request: Request, settings: Settings = Depends(get_app_settings)) -> dict:  # noqa: B008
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

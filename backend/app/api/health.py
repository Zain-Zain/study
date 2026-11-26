from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/health")
def health(request: Request) -> dict:
    settings = request.app.state.settings
    return {
        "status": "ok",
        "ai": {
            "configured": settings.anthropic_api_key is not None,
            "model": settings.anthropic_model,
        },
    }

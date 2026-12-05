from app.ai.service import AnthropicService

_ai: AnthropicService | None = None


def set_ai_service(service: AnthropicService | None) -> None:
    # job handlers don't get the request so the lifespan passes the service in
    global _ai
    _ai = service


def get_ai_service() -> AnthropicService | None:
    return _ai

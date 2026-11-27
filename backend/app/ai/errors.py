from decimal import Decimal


class AiError(Exception):
    """An AI failure that maps to the standard error shape."""

    def __init__(self, code: str, status: int, message: str):
        super().__init__(message)
        self.code = code
        self.status = status
        self.message = message


class AiNotConfigured(AiError):
    def __init__(self) -> None:
        super().__init__(
            "ai_not_configured",
            503,
            "AI features need an Anthropic API key. Add ANTHROPIC_API_KEY to "
            "backend/.env and restart the backend.",
        )


class AiAuthFailed(AiError):
    def __init__(self) -> None:
        super().__init__(
            "ai_auth_failed",
            503,
            "The Anthropic API key was rejected. Check ANTHROPIC_API_KEY in backend/.env.",
        )


class BudgetReached(AiError):
    def __init__(self, cap: Decimal) -> None:
        super().__init__(
            "budget_reached",
            402,
            f"This month's AI budget of ${cap:.2f} is used up. It resets on the 1st.",
        )
        self.cap = cap


class RateLimited(AiError):
    def __init__(self) -> None:
        super().__init__(
            "rate_limited", 429, "Too many AI requests in the last hour. Try again later."
        )


class AiUnavailable(AiError):
    def __init__(self) -> None:
        super().__init__(
            "ai_unavailable",
            503,
            "Claude is unavailable right now. Try again in a few minutes.",
        )


class AiRefused(AiError):
    def __init__(self) -> None:
        super().__init__("ai_refused", 422, "Claude declined to process this content.")


class AiBadOutput(AiError):
    def __init__(self) -> None:
        super().__init__("ai_bad_output", 502, "Claude's answer couldn't be used. Try again.")


class PromptTooLarge(AiError):
    def __init__(self) -> None:
        super().__init__(
            "prompt_too_large", 422, "This request is too large to send to Claude."
        )

import logging
import time
from typing import TypeVar

import anthropic
from pydantic import BaseModel, ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.ai import pricing
from app.ai.errors import (
    AiAuthFailed,
    AiBadOutput,
    AiError,
    AiNotConfigured,
    AiRefused,
    AiUnavailable,
    PromptTooLarge,
)
from app.core.config import Settings
from app.models import User
from app.services.usage import (
    check_budget,
    check_hourly_limit,
    record_usage,
    usage_figures,
)

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def _has_pending_writes(db: Session) -> bool:
    """True if `db` holds writes that are not committed yet.

    SQLite allows one writer, so the usage row (written in its own session) would
    block on them. Checked directly instead of by listening for flush/commit events,
    which a savepoint rollback or a close() without commit can leave out of step.
    """
    if db.new or db.dirty or db.deleted:
        return True
    if not db.in_transaction():
        return False  # no connection bound yet: don't open one just to look
    raw = db.connection().connection.dbapi_connection
    return bool(getattr(raw, "in_transaction", False))


class AnthropicService:
    """The single door to Claude: budget checks, usage recording and typed errors."""

    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker,
        http_client=None,
        max_retries: int = 2,
    ) -> None:
        self._settings = settings
        self._session_factory = session_factory
        self._http_client = http_client
        self._max_retries = max_retries
        self._client: anthropic.Anthropic | None = None

    @property
    def configured(self) -> bool:
        return (
            self._settings.anthropic_api_key is not None
            and pricing.price_for(self._settings.anthropic_model) is not None
        )

    def _get_client(self) -> anthropic.Anthropic:
        if self._client is None:
            key = self._settings.anthropic_api_key.get_secret_value().strip()
            self._client = anthropic.Anthropic(
                api_key=key,
                timeout=self._settings.ai_request_timeout_s,
                max_retries=self._max_retries,
                http_client=self._http_client,
            )
        return self._client

    def _record(self, *, user, lecture_id, operation, usage, latency_ms, status,
                error_code=None, request_id=None) -> None:
        # Own short session, committed at once: it is the money record and must
        # survive a rollback of the caller's transaction. The cost is logged first
        # so it survives even if the write fails.
        figures = usage_figures(self._settings.anthropic_model, usage)
        line = "ai call op=%s status=%s in=%s out=%s cost=%s request_id=%s" % (  # noqa: UP031
            operation,
            status,
            figures["input_tokens"],
            figures["output_tokens"],
            figures["cost_usd"],
            request_id,
        )
        log.info(line)
        # The lecture may have been deleted while the call was in flight; the money
        # record must survive that, so fall back to a row without a lecture.
        for target in (lecture_id, None) if lecture_id is not None else (None,):
            try:
                with self._session_factory() as session:
                    record_usage(
                        session,
                        user_id=user.id,
                        lecture_id=target,
                        operation=operation,
                        model=self._settings.anthropic_model,
                        usage=usage,
                        latency_ms=latency_ms,
                        status=status,
                        error_code=error_code,
                        request_id=request_id,
                    )
                    session.commit()
                return
            except IntegrityError:
                if target is None:
                    log.error("ai usage NOT recorded (IntegrityError): %s", line)
                    raise AiUnavailable() from None
            except SQLAlchemyError as exc:
                log.error("ai usage NOT recorded (%s): %s", type(exc).__name__, line)
                raise AiUnavailable() from exc

    def parse(
        self,
        db: Session,
        *,
        user: User,
        operation: str,
        lecture_id: int | None,
        system: str,
        messages: list[dict],
        output_format: type[T],
        max_tokens: int,
        effort: str,
        estimated_input_tokens: int,
    ) -> T:
        """Call Claude and return the validated output.

        Precondition: `db` has no uncommitted writes (commit your own work first).
        The usage row is committed in a separate session, and SQLite allows only one
        writer, so pending writes would make that commit fail.
        """
        if _has_pending_writes(db):
            raise RuntimeError(
                "AnthropicService.parse needs a session with no pending writes; commit first"
            )
        if not self.configured:
            raise AiNotConfigured()
        settings = self._settings
        if estimated_input_tokens > settings.ai_max_input_tokens:
            raise PromptTooLarge()
        check_hourly_limit(db, settings, user)
        check_budget(
            db,
            settings,
            user,
            pricing.estimate_usd(settings.anthropic_model, estimated_input_tokens, max_tokens),
        )

        ctx = {"user": user, "lecture_id": lecture_id, "operation": operation}
        started = time.monotonic()

        def elapsed_ms() -> int:
            return int((time.monotonic() - started) * 1000)

        # messages.create + our own validation, not messages.parse: parse raises on
        # truncated or invalid JSON and drops the response, and with it the usage
        # that was billed. The schema is the SDK's own transform, as parse sends it.
        try:
            response = self._get_client().messages.create(
                model=settings.anthropic_model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
                output_config={
                    "effort": effort,
                    "format": {
                        "type": "json_schema",
                        "schema": anthropic.transform_schema(output_format),
                    },
                },
            )
        except anthropic.AnthropicError as exc:
            mapped = self._map_error(exc)
            self._record(**ctx, usage=None, latency_ms=elapsed_ms(), status="error",
                         error_code=mapped.code,
                         request_id=getattr(exc, "request_id", None))
            raise mapped from exc

        usage = response.usage.model_dump() if response.usage else None
        request_id = getattr(response, "_request_id", None)
        parsed: T | None = None
        if response.stop_reason == "refusal":
            status, error = "refused", AiRefused()
        elif response.stop_reason == "max_tokens":
            status, error = "bad_output", AiBadOutput()
        else:
            text = "".join(b.text for b in response.content if b.type == "text")
            try:
                parsed = output_format.model_validate_json(text)
                status, error = "ok", None
            except ValidationError as exc:
                log.warning("ai output failed validation op=%s errors=%s", operation,
                            exc.error_count())
                status, error = "bad_output", AiBadOutput()
        self._record(**ctx, usage=usage, latency_ms=elapsed_ms(), status=status,
                     error_code=error.code if error else None, request_id=request_id)
        if error is not None:
            raise error
        return parsed

    @staticmethod
    def _map_error(exc: anthropic.AnthropicError) -> AiError:
        if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
            return AiAuthFailed()
        if isinstance(exc, anthropic.BadRequestError):
            log.warning("anthropic rejected the request: %s", exc.message)
            return AiBadOutput()
        if isinstance(
            exc,
            anthropic.RateLimitError
            | anthropic.APIConnectionError
            | anthropic.InternalServerError,
        ):
            return AiUnavailable()
        if isinstance(exc, anthropic.APIStatusError):
            if exc.status_code >= 500:
                return AiUnavailable()
            log.warning("anthropic returned %s: %s", exc.status_code, exc.message)
            return AiBadOutput()
        return AiUnavailable()

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.ai.errors import AiError

logger = logging.getLogger(__name__)


class AppError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        fields: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.fields = fields
        self.status_code = status_code
        self.code = code
        self.message = message


def file_too_large(max_upload_bytes: int) -> AppError:
    megabytes = max(1, max_upload_bytes // (1024 * 1024))
    return AppError(413, "file_too_large", f"PDFs can be at most {megabytes} MB.")


def job_running() -> AppError:
    return AppError(409, "job_running", "This lecture already has work in progress.")


_LOCATIONS = {"body", "query", "path", "header", "cookie"}


def _body(code: str, message: str, **extra) -> dict:
    return {"error": {"code": code, "message": message, **extra}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError):
        return JSONResponse(
            _body(exc.code, exc.message, **({"fields": exc.fields} if exc.fields else {})),
            status_code=exc.status_code,
        )

    @app.exception_handler(AiError)
    async def _ai_error(request: Request, exc: AiError):
        return JSONResponse(_body(exc.code, exc.message), status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        fields: dict[str, str] = {}
        for err in exc.errors():
            loc = err["loc"]
            if loc and loc[0] in _LOCATIONS:
                loc = loc[1:]
            fields.setdefault(".".join(str(p) for p in loc), err["msg"])
        return JSONResponse(
            _body("validation_error", "Request validation failed", fields=fields),
            status_code=422,
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            _body(f"http_{exc.status_code}", str(exc.detail)),
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        logger.error(
            "Unhandled exception on %s %s",
            request.method,
            request.url.path,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        return JSONResponse(
            _body("internal_error", "Internal server error"), status_code=500
        )

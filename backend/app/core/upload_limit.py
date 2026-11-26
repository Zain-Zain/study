import re

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.errors import file_too_large

UPLOAD_PATH = re.compile(r"^/api/subjects/[^/]+/lectures/?$")
OVERHEAD_BYTES = 1024 * 1024  # multipart framing and the optional title field


class UploadSizeLimitMiddleware:
    """Reject an oversized upload from its Content-Length before the body is parsed."""

    def __init__(self, app: ASGIApp, max_upload_bytes: int) -> None:
        self.app = app
        self.max_upload_bytes = max_upload_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] == "POST" and UPLOAD_PATH.match(scope["path"]):
            for name, value in scope["headers"]:
                if name == b"content-length":
                    try:
                        length = int(value)
                    except ValueError:
                        break
                    if length > self.max_upload_bytes + OVERHEAD_BYTES:
                        error = file_too_large(self.max_upload_bytes)
                        response = JSONResponse(
                            {"error": {"code": error.code, "message": error.message}},
                            status_code=error.status_code,
                        )
                        await response(scope, receive, send)
                        return
                    break
        await self.app(scope, receive, send)

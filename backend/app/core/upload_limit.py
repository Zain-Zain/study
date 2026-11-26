import re

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.errors import file_too_large

UPLOAD_PATH = re.compile(r"^/api/subjects/[^/]+/lectures/?$")
OVERHEAD_BYTES = 1024 * 1024  # multipart framing and the optional title field


class UploadSizeLimitMiddleware:
    """Reject an oversized upload before the body is parsed, or as soon as the streamed
    body passes the limit when no Content-Length was sent."""

    def __init__(self, app: ASGIApp, max_upload_bytes: int) -> None:
        self.app = app
        self.max_upload_bytes = max_upload_bytes

    async def _reject(self, scope: Scope, receive: Receive, send: Send) -> None:
        error = file_too_large(self.max_upload_bytes)
        response = JSONResponse(
            {"error": {"code": error.code, "message": error.message}},
            status_code=error.status_code,
        )
        await response(scope, receive, send)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not (
            scope["type"] == "http"
            and scope["method"] == "POST"
            and UPLOAD_PATH.match(scope["path"])
        ):
            await self.app(scope, receive, send)
            return

        limit = self.max_upload_bytes + OVERHEAD_BYTES
        for name, value in scope["headers"]:
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    break
                if declared > limit:
                    await self._reject(scope, receive, send)
                    return
                break

        received = 0
        exceeded = False

        async def counting_receive() -> Message:
            nonlocal received, exceeded
            if exceeded:
                return {"type": "http.disconnect"}
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    return {"type": "http.disconnect"}
            return message

        async def guarded_send(message: Message) -> None:
            if not exceeded:
                await send(message)

        try:
            await self.app(scope, counting_receive, guarded_send)
        except Exception:
            if not exceeded:
                raise
        if exceeded:
            await self._reject(scope, receive, send)

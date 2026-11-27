from urllib.parse import urlsplit

from starlette.responses import JSONResponse

UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


class OriginCheckMiddleware:
    """CSRF guard: unsafe /api requests must come from our own host or a listed origin."""

    def __init__(self, app, allowed: list[str]):
        self.app = app
        self.allowed = set(allowed)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] in UNSAFE and scope["path"].startswith("/api"):
            headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
            origin = headers.get("origin")
            ok = origin is not None and (
                origin in self.allowed or urlsplit(origin).netloc == headers.get("host")
            )
            if not ok:
                body = {"error": {"code": "bad_origin", "message": "Request origin not allowed."}}
                await JSONResponse(body, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)

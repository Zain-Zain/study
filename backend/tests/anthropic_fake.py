import copy
import json
from pathlib import Path

import anthropic
import httpx2

from app.ai.service import AnthropicService

FIXTURES = Path(__file__).parent / "fixtures" / "anthropic"
REQUEST_ID = "req_test_0123456789"


def fixture_response() -> dict:
    return json.loads((FIXTURES / "messages-response.json").read_text())


def variant(*, stop_reason=None, content=None, text=None) -> dict:
    body = copy.deepcopy(fixture_response())
    if stop_reason is not None:
        body["stop_reason"] = stop_reason
    if content is not None:
        body["content"] = content
    if text is not None:
        body["content"] = [{"type": "text", "text": text}]
    return body


def error_body(kind: str, message: str = "boom") -> dict:
    return {"type": "error", "error": {"type": kind, "message": message}}


class FakeAnthropic:
    """Queues responses for an httpx2.MockTransport and records what was sent."""

    def __init__(self, *queued, hook=None):
        self.hook = hook  # called with the request body before each response
        self.queue = list(queued) or [fixture_response()]
        self.requests: list[dict] = []
        self.calls = 0

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.calls += 1
        self.requests.append(json.loads(request.content))
        if self.hook is not None:
            self.hook(self.requests[-1])
        item = self.queue.pop(0) if len(self.queue) > 1 else self.queue[0]
        if isinstance(item, Exception):
            raise item
        if isinstance(item, tuple):
            status, body = item
        else:
            status, body = 200, item
        return httpx2.Response(status, json=body, headers={"request-id": REQUEST_ID})

    def http_client(self):
        return anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self.handler))


def make_service(settings, factory, fake: FakeAnthropic, *, max_retries=0) -> AnthropicService:
    return AnthropicService(
        settings, factory, http_client=fake.http_client(), max_retries=max_retries
    )

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import Settings
from app.main import create_app


def test_health_reports_ai_not_configured_without_key(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["ai"] == {"configured": False, "model": "claude-haiku-5-5"}


def test_health_reports_ai_configured_with_key(settings):
    s = settings.model_copy(update={"anthropic_api_key": SecretStr("sk-test")})
    with TestClient(create_app(s)) as c:
        assert c.get("/api/health").json()["ai"]["configured"] is True


def test_unknown_route_uses_error_shape(client):
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "http_404", "message": "Not Found"}}


def test_key_never_appears_in_health(settings):
    s = settings.model_copy(update={"anthropic_api_key": SecretStr("sk-secret-value")})
    with TestClient(create_app(s)) as c:
        assert "sk-secret-value" not in c.get("/api/health").text


@pytest.mark.parametrize("blank", ["", "   "])
def test_blank_api_key_is_treated_as_unset(settings, blank):
    s = Settings.model_validate(
        {**settings.model_dump(), "anthropic_api_key": blank}
    )
    assert s.anthropic_api_key is None
    with TestClient(create_app(s)) as c:
        assert c.get("/api/health").json()["ai"]["configured"] is False

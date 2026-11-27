import pytest
from pydantic import SecretStr

from app.ai.service import AnthropicService
from tests import conftest


class FakeItem:
    def __init__(self, live):
        self.live = live
        self.markers = []

    def get_closest_marker(self, name):
        return object() if (name == "live" and self.live) else None

    def add_marker(self, marker):
        self.markers.append(marker)


def test_live_items_are_skipped_without_the_env_var(monkeypatch):
    monkeypatch.delenv("LECTURE_STUDY_LIVE", raising=False)
    live, normal = FakeItem(True), FakeItem(False)
    conftest.pytest_collection_modifyitems(None, [live, normal])
    assert len(live.markers) == 1
    assert "LECTURE_STUDY_LIVE=1" in live.markers[0].kwargs["reason"]
    assert normal.markers == []


def test_live_items_run_with_the_env_var(monkeypatch):
    monkeypatch.setenv("LECTURE_STUDY_LIVE", "1")
    live = FakeItem(True)
    conftest.pytest_collection_modifyitems(None, [live])
    assert live.markers == []


def test_real_client_is_refused_in_normal_tests(settings, factory):
    keyed = settings.model_copy(update={"anthropic_api_key": SecretStr("sk-ant-test-key")})
    service = AnthropicService(keyed, factory)
    with pytest.raises(RuntimeError, match="real Anthropic client"):
        service._get_client()

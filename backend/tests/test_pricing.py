from decimal import Decimal

import pytest

from app.ai import pricing
from app.ai.errors import BudgetReached
from app.core.config import Settings

MODEL = "claude-haiku-5-5"


def test_cost_known_values():
    assert pricing.cost_usd(MODEL, input_tokens=1533, output_tokens=428) == Decimal("0.000367")
    assert pricing.cost_usd(
        MODEL, input_tokens=0, output_tokens=0, cache_read=1_000_000
    ) == Decimal("0.010000")
    assert pricing.cost_usd(
        MODEL, input_tokens=0, output_tokens=0, cache_creation_5m=1_000_000
    ) == Decimal("0.125000")
    assert pricing.cost_usd(
        MODEL, input_tokens=0, output_tokens=0, cache_creation_1h=1_000_000
    ) == Decimal("0.200000")


def test_image_tokens():
    assert pricing.image_tokens(1280, 720) == 1229


def test_text_tokens_rounds_up():
    assert pricing.text_tokens("abcd") == 2
    assert pricing.text_tokens("") == 0


def test_estimate_usd():
    assert pricing.estimate_usd(MODEL, 1_000_000, 1_000_000) == Decimal("0.600000")


def test_unknown_model_has_no_price():
    assert pricing.price_for("other") is None
    with pytest.raises(ValueError):
        pricing.cost_usd("other", input_tokens=1, output_tokens=1)


def test_key_whitespace_stripped():
    s = Settings(_env_file=None, anthropic_api_key="  sk-test \n")
    assert s.anthropic_api_key.get_secret_value() == "sk-test"
    assert Settings(_env_file=None, anthropic_api_key="   ").anthropic_api_key is None


def test_fixture_settings_never_see_a_real_key(settings, monkeypatch):
    # backend/.env may hold a real key; the fixture must never pick it up.
    assert settings.anthropic_api_key is None
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-from-env")
    forced = Settings(_env_file=None, anthropic_api_key=None)
    assert forced.anthropic_api_key is None


def test_budget_reached_message_formats_cap():
    err = BudgetReached(Decimal(5))
    assert err.message == "This month's AI budget of $5.00 is used up. It resets on the 1st."
    assert (err.code, err.status) == ("budget_reached", 402)


def test_estimate_usd_cache_write():
    # input part only: 1M tokens at the 5-minute cache-write rate
    assert pricing.estimate_usd(MODEL, 1_000_000, 0, cache_write=True) == Decimal("0.125")
    assert pricing.estimate_usd(MODEL, 1_000_000, 0) == Decimal("0.1")

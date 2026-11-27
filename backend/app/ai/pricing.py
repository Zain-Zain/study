import math
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_MILLION = Decimal(1_000_000)
_QUANTUM = Decimal("0.000001")


@dataclass(frozen=True)
class ModelPrice:
    """USD per million tokens."""

    input: Decimal
    output: Decimal
    cache_write_5m: Decimal
    cache_write_1h: Decimal
    cache_read: Decimal


PRICES: dict[str, ModelPrice] = {
    "claude-haiku-5-5": ModelPrice(
        input=Decimal("0.10"),
        output=Decimal("0.50"),
        cache_write_5m=Decimal("0.125"),
        cache_write_1h=Decimal("0.20"),
        cache_read=Decimal("0.01"),
    )
}


def price_for(model: str) -> ModelPrice | None:
    return PRICES.get(model)


def _require(model: str) -> ModelPrice:
    price = price_for(model)
    if price is None:
        raise ValueError(f"no price for model {model!r}")
    return price


def cost_usd(
    model: str,
    *,
    input_tokens: int,
    output_tokens: int,
    cache_creation_5m: int = 0,
    cache_creation_1h: int = 0,
    cache_read: int = 0,
) -> Decimal:
    p = _require(model)
    total = (
        p.input * input_tokens
        + p.output * output_tokens
        + p.cache_write_5m * cache_creation_5m
        + p.cache_write_1h * cache_creation_1h
        + p.cache_read * cache_read
    ) / _MILLION
    return total.quantize(_QUANTUM, rounding=ROUND_HALF_UP)


def image_tokens(width: int, height: int) -> int:
    return math.ceil(width * height / 750)


def text_tokens(text: str) -> int:
    return math.ceil(len(text) / 3)


def estimate_usd(
    model: str, input_tokens: int, output_tokens: int, cache_write: bool = False
) -> Decimal:
    """Worst-case cost of a call; `cache_write` prices the input at the 5-minute cache-write rate."""
    if cache_write:
        return cost_usd(
            model,
            input_tokens=0,
            output_tokens=output_tokens,
            cache_creation_5m=input_tokens,
        )
    return cost_usd(model, input_tokens=input_tokens, output_tokens=output_tokens)

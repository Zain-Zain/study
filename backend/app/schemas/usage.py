from decimal import Decimal

from pydantic import BaseModel


class UsageTotals(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int
    cache_read_input_tokens: int
    cost_usd: Decimal


class UsageByOperation(BaseModel):
    operation: str
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal


class UsageByDay(BaseModel):
    date: str
    calls: int
    cost_usd: Decimal


class UsageBudget(BaseModel):
    app_cap_usd: Decimal
    app_spent_usd: Decimal
    user_cap_usd: Decimal | None
    user_spent_usd: Decimal


class UsageOut(BaseModel):
    month: str
    totals: UsageTotals
    by_operation: list[UsageByOperation]
    by_day: list[UsageByDay]
    budget: UsageBudget


class AiStatusOut(BaseModel):
    configured: bool
    model: str
    monthly_cap_usd: Decimal
    spent_usd: Decimal
    remaining_usd: Decimal

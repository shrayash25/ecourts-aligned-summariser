"""Postgres usage log: one row per LLM call, so spend can be reported (`rag usage`)."""

from dataclasses import dataclass

from sqlalchemy import Engine, func, select

from ecourts_rag.llm.client import Usage
from ecourts_rag.store.db import session_scope
from ecourts_rag.store.models import LLMUsageRow


class PgUsage:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def record(self, usage: Usage) -> None:
        with session_scope(self.engine) as s:
            s.add(
                LLMUsageRow(
                    model=usage.model,
                    purpose=usage.purpose,
                    outcome=usage.outcome,
                    prompt_tokens=usage.prompt_tokens,
                    completion_tokens=usage.completion_tokens,
                )
            )


@dataclass(frozen=True)
class UsageLine:
    model: str
    purpose: str
    outcome: str
    calls: int
    prompt_tokens: int
    completion_tokens: int


def usage_summary(engine: Engine) -> list[UsageLine]:
    with session_scope(engine) as s:
        rows = s.execute(
            select(
                LLMUsageRow.model,
                LLMUsageRow.purpose,
                LLMUsageRow.outcome,
                func.count(),
                func.coalesce(func.sum(LLMUsageRow.prompt_tokens), 0),
                func.coalesce(func.sum(LLMUsageRow.completion_tokens), 0),
            )
            .group_by(LLMUsageRow.model, LLMUsageRow.purpose, LLMUsageRow.outcome)
            .order_by(LLMUsageRow.model, LLMUsageRow.purpose, LLMUsageRow.outcome)
        ).all()
    return [UsageLine(m, p, o, int(n), int(pt), int(ct)) for m, p, o, n, pt, ct in rows]


def estimated_cost(lines: list[UsageLine], input_per_m: float, output_per_m: float) -> float:
    """USD at the given paid-tier list prices. Only successful calls are billed."""
    ok = [x for x in lines if x.outcome == "ok"]
    return (
        sum(x.prompt_tokens for x in ok) / 1e6 * input_per_m
        + sum(x.completion_tokens for x in ok) / 1e6 * output_per_m
    )

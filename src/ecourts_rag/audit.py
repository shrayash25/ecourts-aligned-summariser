"""Audit log writer (R28): one row per /chat request, no user identity."""

from dataclasses import asdict
from typing import Any

from sqlalchemy import Engine

from ecourts_rag.answer.models import Answer
from ecourts_rag.store.db import session_scope
from ecourts_rag.store.models import AuditRecord


def answer_to_json(answer: Answer) -> dict[str, Any]:
    """The answer as sent to the UI (no trace, no internal notes)."""
    data = asdict(answer)
    data.pop("trace", None)
    data.pop("notes", None)
    for c in data["citations"]:
        c["decision_date"] = c["decision_date"].isoformat()
    return data


class AuditLog:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def write(
        self,
        answer: Answer,
        *,
        question: str,
        filters: dict[str, Any],
        session_id: str | None,
        latency_ms: int,
    ) -> None:
        retrieved = answer.trace.get("retrieved", [])
        raw = answer.trace.get("raw_output")
        with session_scope(self.engine) as s:
            s.add(
                AuditRecord(
                    request_id=answer.request_id,
                    session_id=session_id,
                    question=question,
                    filters=filters,
                    retrieved=retrieved if isinstance(retrieved, list) else [],
                    raw_output=raw if isinstance(raw, str) else None,
                    guardrail_notes=list(answer.notes),
                    status=answer.status,
                    refusal_reason=answer.refusal_reason,
                    final_answer=answer_to_json(answer),
                    model=answer.model,
                    prompt_version=answer.prompt_version,
                    latency_ms=latency_ms,
                )
            )

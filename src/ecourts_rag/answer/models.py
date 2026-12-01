"""Answer object returned to the UI (PRD section 4.2)."""

from dataclasses import dataclass, field
from datetime import date
from typing import Literal

DISCLAIMER = "AI-generated. Not legal advice. Check the cited source."
ABSTAIN_MESSAGE = "I could not find this in the indexed judgments."

Status = Literal["answered", "abstained", "refused", "chat"]
Support = Literal["supported", "unsupported", "unverified"]


@dataclass(frozen=True)
class AnswerSentence:
    text: str
    citations: list[str]
    support: Support


@dataclass(frozen=True)
class Turn:
    """An earlier question and its answer sentences, for follow-up questions (R17)."""

    question: str
    answer_sentences: list[str]
    status: str | None = "answered"


@dataclass(frozen=True)
class CitationOut:
    chunk_id: str
    case_id: str
    case_title: str
    court: str
    decision_date: date
    paragraphs: list[int]
    quote: str
    is_translation: bool
    source_url: str


@dataclass
class Answer:
    status: Status
    sentences: list[AnswerSentence]
    citations: list[CitationOut]
    request_id: str
    model: str | None = None
    prompt_version: str | None = None
    message: str | None = None  # shown when there are no sentences
    # What the question asked that the excerpts do not cover (no facts, so no citation).
    not_covered: str | None = None
    refusal_reason: str | None = None
    notes: list[str] = field(default_factory=list)  # internal: why sentences were changed
    # Internal, for the audit log (R28); never sent to the UI as is.
    trace: dict[str, object] = field(default_factory=dict)
    ai_generated: bool = True
    disclaimer: str = DISCLAIMER

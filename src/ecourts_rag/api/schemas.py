"""Request and response models for the HTTP API (PRD section 4.2). Limits are part of the
contract: question <= 2000 chars, page_size <= 100, session_id <= 64 safe chars."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SAFE_ID = r"^[A-Za-z0-9_-]{1,64}$"


class ChatFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    court: str | None = Field(default=None, max_length=200)
    case_type: str | None = Field(default=None, max_length=32)
    category: str | None = Field(default=None, max_length=200)
    outcome: str | None = Field(default=None, max_length=32)
    language: str | None = Field(default=None, pattern=r"^[a-z]{2,3}$")
    year_from: int | None = Field(default=None, ge=1800, le=2200)
    year_to: int | None = Field(default=None, ge=1800, le=2200)


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = Field(default=None, pattern=SAFE_ID)
    case_id: str | None = Field(default=None, pattern=SAFE_ID)
    filters: ChatFilters = Field(default_factory=ChatFilters)


class SentenceOut(BaseModel):
    text: str
    citations: list[str]
    support: Literal["supported", "unsupported", "unverified"]


class CitationOut(BaseModel):
    chunk_id: str
    case_id: str
    case_title: str
    court: str
    decision_date: date
    paragraphs: list[int]
    quote: str
    is_translation: bool
    source_url: str


class ChatResponse(BaseModel):
    status: Literal["answered", "abstained", "refused", "chat"]
    refusal_reason: str | None
    message: str | None
    not_covered: str | None = None
    sentences: list[SentenceOut]
    citations: list[CitationOut]
    ai_generated: bool
    disclaimer: str
    request_id: str
    session_id: str
    model: str | None
    prompt_version: str | None


class ErrorResponse(BaseModel):
    error: str
    message: str
    ai_generated: bool = True
    disclaimer: str


class CaseSummary(BaseModel):
    case_id: str
    title: str
    court: str
    decision_date: date
    case_type: str
    category: str
    outcome: str
    language_original: str
    is_translation: bool


class CasePage(BaseModel):
    items: list[CaseSummary]
    total: int
    page: int
    page_size: int


class ListedCitationOut(BaseModel):
    text: str
    kind: str
    paragraph: int
    found_in_text: bool


class CaseDetail(CaseSummary):
    bench: list[str]
    case_number: str
    neutral_citation: str | None
    statutes: list[str]
    translation_method: str | None
    source_url: str
    summary: str
    summary_ai_generated: bool
    summary_method: str
    paragraph_count: int
    citations: list[ListedCitationOut]
    disclaimer: str


class ParagraphOut(BaseModel):
    paragraph_id: str
    case_id: str
    n: int
    text: str
    is_translation: bool
    source_url: str


MAX_PARAGRAPH_RANGE = 200


class ParagraphRange(BaseModel):
    """A run of paragraphs, so the UI can open a whole judgment in one or two calls."""

    case_id: str
    is_translation: bool
    source_url: str
    paragraph_count: int
    items: list[ParagraphOut]
    next_from: int | None = Field(description="First paragraph after this range; null at the end")


class FeedbackIn(BaseModel):
    """Feedback on one answer (HAI guideline G15) or a problem report (contestability).
    Linked to the answer by request_id. Extra fields are rejected, so no identity can be sent."""

    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,32}$")
    kind: Literal["thumb", "report"]
    sentence: int | None = Field(
        default=None, ge=0, le=1000, description="0-based; required for thumb"
    )
    value: Literal["up", "down"] | None = Field(
        default=None, description="thumb only; null clears an earlier thumb"
    )
    category: (
        Literal["wrong_fact", "wrong_case", "wrong_outcome", "bad_citation", "missing", "other"]
        | None
    ) = Field(default=None, description="required for report")
    comment: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _fields_match_kind(self) -> "FeedbackIn":
        if self.kind == "thumb":
            if self.sentence is None:
                raise ValueError("a thumb needs the sentence it is about")
            if self.category is not None:
                raise ValueError("category is for reports only")
        if self.kind == "report":
            if self.category is None:
                raise ValueError("a report needs a category")
            if self.value is not None:
                raise ValueError("value is for thumbs only")
        return self


class FeedbackOut(BaseModel):
    feedback_id: int
    request_id: str
    created_at: datetime
    message: str


class Count(BaseModel):
    key: str
    count: int


class StatsOut(BaseModel):
    total_cases: int
    by_case_type: list[Count]
    by_category: list[Count]
    by_court: list[Count]
    by_year: list[Count]
    by_language: list[Count]
    by_outcome: list[Count]
    note: str


class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    cases: int
    chunks: int
    embedder: str
    llm_configured: bool


class SessionOut(BaseModel):
    session_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    turn_count: int


class SessionPage(BaseModel):
    items: list[SessionOut]
    total: int
    page: int
    page_size: int


class TurnOut(BaseModel):
    turn: int
    question: str
    status: str | None
    answer: ChatResponse | None
    created_at: datetime


class SessionDetail(SessionOut):
    turns: list[TurnOut]

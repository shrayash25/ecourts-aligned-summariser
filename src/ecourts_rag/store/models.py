"""Database schema. One row per case, paragraph, legal reference and chunk.

IDs are stable strings so that citations in answers stay valid across re-runs:
  paragraph: "<case_id>#p<n>"
  chunk:     "<case_id>#p<from>" or "<case_id>#p<from>-<to>"
"""

from datetime import date, datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    ARRAY,
    Boolean,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from ecourts_rag.config import EMBEDDING_DIM


class Base(DeclarativeBase):
    pass


class Case(Base):
    __tablename__ = "cases"

    case_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    court: Mapped[str] = mapped_column(Text)
    bench: Mapped[list[str]] = mapped_column(ARRAY(Text))
    decision_date: Mapped[date] = mapped_column(Date)
    case_number: Mapped[str] = mapped_column(Text)
    neutral_citation: Mapped[str | None] = mapped_column(Text)
    case_type: Mapped[str] = mapped_column(String(32))
    category: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String(32))
    statutes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    language_original: Mapped[str] = mapped_column(String(8))
    translation_method: Mapped[str | None] = mapped_column(String(32))
    source_url: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    summary_method: Mapped[str] = mapped_column(Text)
    sensitive_screen: Mapped[bool] = mapped_column(Boolean)
    content_hash: Mapped[str] = mapped_column(String(64))
    loaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Paragraph(Base):
    __tablename__ = "paragraphs"
    __table_args__ = (UniqueConstraint("case_id", "n"),)

    paragraph_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id", ondelete="CASCADE"))
    n: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)


class LegalRef(Base):
    """A reference found in the text by the extractor (R4)."""

    __tablename__ = "legal_refs"
    __table_args__ = (Index("ix_legal_refs_normalised", "normalised"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    paragraph_id: Mapped[str] = mapped_column(
        ForeignKey("paragraphs.paragraph_id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.case_id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    raw: Mapped[str] = mapped_column(Text)
    normalised: Mapped[str] = mapped_column(Text)


class ListedCitation(Base):
    """A citation listed in metadata by the documents workstream, with the R38 check result."""

    __tablename__ = "listed_citations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("cases.case_id", ondelete="CASCADE"), index=True
    )
    paragraph: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)
    found_in_text: Mapped[bool] = mapped_column(Boolean)


class Chunk(Base):
    __tablename__ = "chunks"

    chunk_id: Mapped[str] = mapped_column(String(96), primary_key=True)
    case_id: Mapped[str] = mapped_column(
        ForeignKey("cases.case_id", ondelete="CASCADE"), index=True
    )
    para_from: Mapped[int] = mapped_column(Integer)
    para_to: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    # The case title. Judgments say "the appellant", not the party names, so a question that
    # names the parties only finds the case if the title is part of the keyword index.
    context: Mapped[str] = mapped_column(Text, server_default="")
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    tsv: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "setweight(to_tsvector('english', context), 'B') || "
            "setweight(to_tsvector('english', text), 'A')",
            persisted=True,
        ),
    )
    embedder: Mapped[str] = mapped_column(String(64))


class LLMUsageRow(Base):
    """One row per LLM call (or cache hit), for spend tracking. No question text is stored."""

    __tablename__ = "llm_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    model: Mapped[str] = mapped_column(String(128))
    purpose: Mapped[str] = mapped_column(String(64))
    outcome: Mapped[str] = mapped_column(String(32))
    prompt_tokens: Mapped[int] = mapped_column(Integer, server_default="0")
    completion_tokens: Mapped[int] = mapped_column(Integer, server_default="0")


class LLMCacheEntry(Base):
    """Cached LLM responses, keyed by model, prompt version, messages and parameters (R39)."""

    __tablename__ = "llm_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(128))
    response: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditRecord(Base):
    """One row per /chat request (R28). Holds no user identity: no IP, no user agent."""

    __tablename__ = "audit_log"

    request_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    session_id: Mapped[str | None] = mapped_column(String(64))
    question: Mapped[str] = mapped_column(Text)
    filters: Mapped[dict[str, object]] = mapped_column(JSONB)
    retrieved: Mapped[list[dict[str, object]]] = mapped_column(JSONB)
    raw_output: Mapped[str | None] = mapped_column(Text)
    guardrail_notes: Mapped[list[str]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16))
    refusal_reason: Mapped[str | None] = mapped_column(String(32))
    final_answer: Mapped[dict[str, object]] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(String(128))
    prompt_version: Mapped[str | None] = mapped_column(String(32))
    latency_ms: Mapped[int] = mapped_column(Integer)


class ChatSession(Base):
    """One chat. Local, single-user: there are no accounts, so every session is visible to
    whoever runs the API."""

    __tablename__ = "chat_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class ChatTurn(Base):
    """One question and its answer in a chat (R17). The full answer is kept so a chat can
    be read back exactly as it was shown."""

    __tablename__ = "chat_turns"
    __table_args__ = (UniqueConstraint("session_id", "turn"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("chat_sessions.session_id", ondelete="CASCADE"), index=True
    )
    turn: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    answer_sentences: Mapped[list[str]] = mapped_column(JSONB)
    request_id: Mapped[str | None] = mapped_column(String(32))
    status: Mapped[str | None] = mapped_column(String(16))
    answer: Mapped[dict[str, object] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Feedback(Base):
    """Feedback on an answer from the UI: a thumb on one sentence (G15) or a problem report
    (contestability). Linked to the audit row by request_id. Holds no user identity: no IP,
    no user agent, no account. Reviewed by the team; it never changes answers automatically."""

    __tablename__ = "feedback"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    request_id: Mapped[str] = mapped_column(
        ForeignKey("audit_log.request_id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(16))
    sentence: Mapped[int | None] = mapped_column(Integer)
    value: Mapped[str | None] = mapped_column(String(8))
    category: Mapped[str | None] = mapped_column(String(32))
    comment: Mapped[str | None] = mapped_column(Text)

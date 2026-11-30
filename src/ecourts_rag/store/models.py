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
from sqlalchemy.dialects.postgresql import TSVECTOR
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
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    tsv: Mapped[str] = mapped_column(
        TSVECTOR, Computed("to_tsvector('english', text)", persisted=True)
    )
    embedder: Mapped[str] = mapped_column(String(64))


class LLMCacheEntry(Base):
    """Cached LLM responses, keyed by model, prompt version, messages and parameters (R39)."""

    __tablename__ = "llm_cache"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    model: Mapped[str] = mapped_column(String(128))
    response: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

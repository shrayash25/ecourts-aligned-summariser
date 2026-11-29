"""Initial schema: cases, paragraphs, legal_refs, listed_citations, chunks.

Revision ID: 0001_initial
Revises:
"""

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

DIM = 768  # bge-base-en-v1.5


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "cases",
        sa.Column("case_id", sa.String(64), primary_key=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("court", sa.Text, nullable=False),
        sa.Column("bench", postgresql.ARRAY(sa.Text), nullable=False),
        sa.Column("decision_date", sa.Date, nullable=False),
        sa.Column("case_number", sa.Text, nullable=False),
        sa.Column("neutral_citation", sa.Text),
        sa.Column("case_type", sa.String(32), nullable=False),
        sa.Column("category", sa.Text, nullable=False),
        sa.Column("outcome", sa.String(32), nullable=False),
        sa.Column("statutes", postgresql.ARRAY(sa.Text), nullable=False),
        sa.Column("language_original", sa.String(8), nullable=False),
        sa.Column("translation_method", sa.String(32)),
        sa.Column("source_url", sa.Text, nullable=False),
        sa.Column("summary", sa.Text, nullable=False),
        sa.Column("summary_method", sa.Text, nullable=False),
        sa.Column("sensitive_screen", sa.Boolean, nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column(
            "loaded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    op.create_table(
        "paragraphs",
        sa.Column("paragraph_id", sa.String(80), primary_key=True),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("cases.case_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("n", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.UniqueConstraint("case_id", "n"),
    )

    op.create_table(
        "legal_refs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "paragraph_id",
            sa.String(80),
            sa.ForeignKey("paragraphs.paragraph_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("cases.case_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("raw", sa.Text, nullable=False),
        sa.Column("normalised", sa.Text, nullable=False),
    )
    op.create_index("ix_legal_refs_paragraph_id", "legal_refs", ["paragraph_id"])
    op.create_index("ix_legal_refs_normalised", "legal_refs", ["normalised"])

    op.create_table(
        "listed_citations",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("cases.case_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("paragraph", sa.Integer, nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("found_in_text", sa.Boolean, nullable=False),
    )
    op.create_index("ix_listed_citations_case_id", "listed_citations", ["case_id"])

    op.create_table(
        "chunks",
        sa.Column("chunk_id", sa.String(96), primary_key=True),
        sa.Column(
            "case_id",
            sa.String(64),
            sa.ForeignKey("cases.case_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("para_from", sa.Integer, nullable=False),
        sa.Column("para_to", sa.Integer, nullable=False),
        sa.Column("text", sa.Text, nullable=False),
        sa.Column("embedding", Vector(DIM), nullable=False),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR,
            sa.Computed("to_tsvector('english', text)", persisted=True),
        ),
        sa.Column("embedder", sa.String(64), nullable=False),
    )
    op.create_index("ix_chunks_case_id", "chunks", ["case_id"])
    op.create_index("ix_chunks_tsv", "chunks", ["tsv"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_table("chunks")
    op.drop_table("listed_citations")
    op.drop_table("legal_refs")
    op.drop_table("paragraphs")
    op.drop_table("cases")

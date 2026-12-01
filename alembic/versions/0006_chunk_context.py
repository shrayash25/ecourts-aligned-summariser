"""Index the case title with every chunk, so questions that name the parties find the case.

Judgments refer to "the appellant" and "the respondent"; the party names are mostly only in
the title. The title is stored per chunk (a generated column cannot read another table) and
weighted below the chunk's own text.

Revision ID: 0006_chunk_context
Revises: 0005_feedback
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006_chunk_context"
down_revision = "0005_feedback"
branch_labels = None
depends_on = None

TSV = (
    "setweight(to_tsvector('english', context), 'B') || "
    "setweight(to_tsvector('english', text), 'A')"
)
OLD_TSV = "to_tsvector('english', text)"


def _replace_tsv(expr: str) -> None:
    op.drop_index("ix_chunks_tsv", table_name="chunks")
    op.drop_column("chunks", "tsv")
    op.add_column(
        "chunks", sa.Column("tsv", postgresql.TSVECTOR, sa.Computed(expr, persisted=True))
    )
    op.create_index("ix_chunks_tsv", "chunks", ["tsv"], postgresql_using="gin")


def upgrade() -> None:
    op.add_column("chunks", sa.Column("context", sa.Text, nullable=False, server_default=""))
    op.execute(
        "UPDATE chunks SET context = cases.title FROM cases WHERE cases.case_id = chunks.case_id"
    )
    _replace_tsv(TSV)


def downgrade() -> None:
    _replace_tsv(OLD_TSV)
    op.drop_column("chunks", "context")

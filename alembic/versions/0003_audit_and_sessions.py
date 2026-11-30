"""Audit log (R28) and chat turns for follow-up questions (R17).

Revision ID: 0003_audit_and_sessions
Revises: 0002_llm_cache
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003_audit_and_sessions"
down_revision = "0002_llm_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column("request_id", sa.String(32), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("session_id", sa.String(64)),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("filters", postgresql.JSONB, nullable=False),
        sa.Column("retrieved", postgresql.JSONB, nullable=False),
        sa.Column("raw_output", sa.Text),
        sa.Column("guardrail_notes", postgresql.JSONB, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("refusal_reason", sa.String(32)),
        sa.Column("final_answer", postgresql.JSONB, nullable=False),
        sa.Column("model", sa.String(128)),
        sa.Column("prompt_version", sa.String(32)),
        sa.Column("latency_ms", sa.Integer, nullable=False),
    )
    op.create_index("ix_audit_log_created_at", "audit_log", ["created_at"])

    op.create_table(
        "chat_turns",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("turn", sa.Integer, nullable=False),
        sa.Column("question", sa.Text, nullable=False),
        sa.Column("answer_sentences", postgresql.JSONB, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("session_id", "turn"),
    )
    op.create_index("ix_chat_turns_session_id", "chat_turns", ["session_id"])


def downgrade() -> None:
    op.drop_table("chat_turns")
    op.drop_table("audit_log")

"""Chat sessions: start, list, read and continue chats (R17).

Adds chat_sessions, and stores the full answer of each turn so a chat can be read back.
Existing turns get a session row (title = their first question).

Revision ID: 0004_chat_sessions
Revises: 0003_audit_and_sessions
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0004_chat_sessions"
down_revision = "0003_audit_and_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_sessions",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_chat_sessions_updated_at", "chat_sessions", ["updated_at"])
    op.execute(
        """
        INSERT INTO chat_sessions (session_id, title, created_at, updated_at)
        SELECT DISTINCT ON (session_id) session_id, left(question, 80),
               min(created_at) OVER (PARTITION BY session_id),
               max(created_at) OVER (PARTITION BY session_id)
        FROM chat_turns ORDER BY session_id, turn
        """
    )
    op.add_column("chat_turns", sa.Column("request_id", sa.String(32)))
    op.add_column("chat_turns", sa.Column("status", sa.String(16)))
    op.add_column("chat_turns", sa.Column("answer", postgresql.JSONB))
    op.create_foreign_key(
        "fk_chat_turns_session",
        "chat_turns",
        "chat_sessions",
        ["session_id"],
        ["session_id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    op.drop_constraint("fk_chat_turns_session", "chat_turns", type_="foreignkey")
    op.drop_column("chat_turns", "answer")
    op.drop_column("chat_turns", "status")
    op.drop_column("chat_turns", "request_id")
    op.drop_table("chat_sessions")

"""Feedback on answers: per-sentence thumbs and problem reports (G15, contestability).

Revision ID: 0005_feedback
Revises: 0004_chat_sessions
"""

import sqlalchemy as sa

from alembic import op

revision = "0005_feedback"
down_revision = "0004_chat_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "feedback",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "request_id",
            sa.String(32),
            sa.ForeignKey("audit_log.request_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("sentence", sa.Integer),
        sa.Column("value", sa.String(8)),
        sa.Column("category", sa.String(32)),
        sa.Column("comment", sa.Text),
        sa.CheckConstraint("kind IN ('thumb', 'report')", name="ck_feedback_kind"),
    )
    op.create_index("ix_feedback_created_at", "feedback", ["created_at"])
    op.create_index("ix_feedback_request_id", "feedback", ["request_id"])


def downgrade() -> None:
    op.drop_table("feedback")

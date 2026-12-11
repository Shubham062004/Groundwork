"""Create topic_mastery table.

Revision ID: 0013_topic_mastery
Revises: 0012_attempts_answers
Create Date: 2026-12-11 13:35:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0013_topic_mastery"
down_revision: str | Sequence[str] | None = "0012_attempts_answers"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "topic_mastery",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("topic_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("alpha", sa.Float(), nullable=False),
        sa.Column("beta", sa.Float(), nullable=False),
        sa.Column("n_questions", sa.Integer(), nullable=False),
        sa.Column("n_attempts", sa.Integer(), nullable=False),
        sa.Column("mastery", sa.Float(), nullable=False),
        sa.Column("label", sa.String(length=32), server_default="not_enough_data", nullable=False),
        sa.Column("trend_direction", sa.String(length=16), server_default="flat", nullable=False),
        sa.Column("trend_delta", sa.Float(), server_default="0.0", nullable=False),
        sa.Column("last_practiced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["topic_id"],
            ["topics.id"],
            name=op.f("fk_topic_mastery_topic_id_topics"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_topic_mastery_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topic_mastery")),
        sa.UniqueConstraint("user_id", "topic_id", name="uq_topic_mastery_user_topic"),
    )
    op.create_index(op.f("ix_topic_mastery_topic_id"), "topic_mastery", ["topic_id"], unique=False)
    op.create_index(op.f("ix_topic_mastery_user_id"), "topic_mastery", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_topic_mastery_user_id"), table_name="topic_mastery")
    op.drop_index(op.f("ix_topic_mastery_topic_id"), table_name="topic_mastery")
    op.drop_table("topic_mastery")

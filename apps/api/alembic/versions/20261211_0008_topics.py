"""Create topics table and link chunks.topic_id foreign key.

Revision ID: 0008_topics
Revises: 0007_chunks
Create Date: 2026-12-11 11:05:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0008_topics"
down_revision: str | Sequence[str] | None = "0007_chunks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "topics",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=180), nullable=False),
        sa.Column("order_index", sa.Integer(), server_default="0", nullable=False),
        sa.Column("source", sa.String(length=16), server_default="auto", nullable=False),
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
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_topics_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["topics.id"],
            name=op.f("fk_topics_parent_id_topics"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_topics_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_topics")),
        sa.UniqueConstraint("document_id", "slug", name="uq_topics_document_slug"),
    )
    op.create_index(op.f("ix_topics_document_id"), "topics", ["document_id"], unique=False)
    op.create_index(op.f("ix_topics_user_id"), "topics", ["user_id"], unique=False)
    op.create_index(
        "ix_topics_user_document_order",
        "topics",
        ["user_id", "document_id", "order_index"],
        unique=False,
    )

    op.create_index(op.f("ix_chunks_topic_id"), "chunks", ["topic_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_chunks_topic_id_topics"),
        "chunks",
        "topics",
        ["topic_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_chunks_topic_id_topics"), "chunks", type_="foreignkey")
    op.drop_index(op.f("ix_chunks_topic_id"), table_name="chunks")
    op.drop_index("ix_topics_user_document_order", table_name="topics")
    op.drop_index(op.f("ix_topics_user_id"), table_name="topics")
    op.drop_index(op.f("ix_topics_document_id"), table_name="topics")
    op.drop_table("topics")

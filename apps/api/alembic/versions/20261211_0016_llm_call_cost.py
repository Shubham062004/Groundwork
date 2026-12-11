"""Add estimated_cost_usd to llm_calls for per-user cost telemetry.

Revision ID: 0016_llm_call_cost
Revises: 0015_audit_events
Create Date: 2026-12-11 15:20:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016_llm_call_cost"
down_revision: str | Sequence[str] | None = "0015_audit_events"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "llm_calls",
        sa.Column(
            "estimated_cost_usd",
            sa.Float(),
            nullable=False,
            server_default=sa.text("0.0"),
        ),
    )


def downgrade() -> None:
    op.drop_column("llm_calls", "estimated_cost_usd")

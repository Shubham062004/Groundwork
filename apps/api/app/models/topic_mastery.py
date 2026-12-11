from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class TopicMastery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Weighted Beta-Bernoulli mastery state for a (user, topic) pair."""

    __tablename__ = "topic_mastery"
    __table_args__ = (UniqueConstraint("user_id", "topic_id", name="uq_topic_mastery_user_topic"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("topics.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    alpha: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    beta: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    n_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    n_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mastery: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    label: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="not_enough_data",
        server_default="not_enough_data",
    )
    trend_direction: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="flat",
        server_default="flat",
    )
    trend_delta: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default="0.0",
    )
    last_practiced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

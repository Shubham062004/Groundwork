from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.ids import uuid7
from app.models.attempt_answer import AttemptAnswer
from app.models.exam import Exam
from app.models.exam_attempt import ExamAttempt
from app.models.question import Question
from app.repositories.base import BaseRepository


class AttemptRepository(BaseRepository[ExamAttempt]):
    """Data access layer for ExamAttempts and AttemptAnswers, strictly scoped by user_id."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_in_progress_for_exam_user(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ExamAttempt | None:
        res = await self.session.execute(
            select(ExamAttempt)
            .where(
                ExamAttempt.exam_id == exam_id,
                ExamAttempt.user_id == user_id,
                ExamAttempt.status == "in_progress",
            )
            .options(selectinload(ExamAttempt.answers))
        )
        return res.scalar_one_or_none()

    async def get_by_id_for_user(
        self,
        *,
        attempt_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ExamAttempt | None:
        res = await self.session.execute(
            select(ExamAttempt)
            .where(ExamAttempt.id == attempt_id, ExamAttempt.user_id == user_id)
            .options(
                selectinload(ExamAttempt.answers),
                selectinload(ExamAttempt.exam)
                .selectinload(Exam.questions)
                .selectinload(Question.sources),
            )
        )
        return res.scalar_one_or_none()

    async def create_attempt(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
        started_at: datetime,
        deadline_at: datetime | None,
        max_score: float,
    ) -> ExamAttempt:
        attempt = ExamAttempt(
            exam_id=exam_id,
            user_id=user_id,
            started_at=started_at,
            deadline_at=deadline_at,
            status="in_progress",
            max_score=max_score,
        )
        self.session.add(attempt)
        await self.session.flush()
        return attempt

    async def upsert_answer(
        self,
        *,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID,
        selected_key: str | None,
        flagged: bool,
        time_spent_ms: int,
        now: datetime,
    ) -> AttemptAnswer:
        selected_payload = {"key": selected_key} if selected_key is not None else None
        answered_at = now if selected_key is not None else None

        stmt = (
            pg_insert(AttemptAnswer)
            .values(
                id=uuid7(),
                attempt_id=attempt_id,
                question_id=question_id,
                selected_json=selected_payload,
                flagged=flagged,
                time_spent_ms=time_spent_ms,
                answered_at=answered_at,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_update(
                constraint="uq_attempt_answers_attempt_question",
                set_={
                    "selected_json": selected_payload,
                    "flagged": flagged,
                    "time_spent_ms": time_spent_ms,
                    "answered_at": answered_at,
                    "updated_at": now,
                },
            )
            .returning(AttemptAnswer)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one()

    async def list_overdue_in_progress_ids(self, *, cutoff: datetime) -> list[uuid.UUID]:
        res = await self.session.execute(
            select(ExamAttempt.id).where(
                ExamAttempt.status == "in_progress",
                ExamAttempt.deadline_at.is_not(None),
                ExamAttempt.deadline_at < cutoff,
            )
        )
        return [row[0] for row in res.all()]

    async def list_completed_for_exam_user(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
        exclude_attempt_id: uuid.UUID,
    ) -> list[ExamAttempt]:
        res = await self.session.execute(
            select(ExamAttempt)
            .where(
                ExamAttempt.exam_id == exam_id,
                ExamAttempt.user_id == user_id,
                ExamAttempt.id != exclude_attempt_id,
                ExamAttempt.status.in_(["submitted", "expired"]),
            )
            .order_by(ExamAttempt.submitted_at.desc())
        )
        return list(res.scalars().all())

    async def list_for_exam_user(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[ExamAttempt]:
        res = await self.session.execute(
            select(ExamAttempt)
            .where(ExamAttempt.exam_id == exam_id, ExamAttempt.user_id == user_id)
            .order_by(ExamAttempt.created_at.desc())
        )
        return list(res.scalars().all())

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.exam import Exam
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.models.topic import Topic
from app.repositories.base import BaseRepository, decode_cursor, encode_cursor


class ExamRepository(BaseRepository[Exam]):
    """Data access layer for Exams, Questions, and QuestionSources, strictly scoped by user_id."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create_exam(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        mode: str,
        settings_json: dict[str, Any],
        generation_report_json: dict[str, Any],
        status: str = "generating",
        version: int = 1,
    ) -> Exam:
        exam = Exam(
            user_id=user_id,
            title=title[:255],
            mode=mode,
            settings_json=settings_json,
            status=status,
            generation_report_json=generation_report_json,
            version=version,
        )
        self.session.add(exam)
        await self.session.flush()
        return exam

    async def get_by_id_for_user(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
        include_questions: bool = False,
    ) -> Exam | None:
        stmt = select(Exam).where(Exam.id == exam_id, Exam.user_id == user_id)
        if include_questions:
            stmt = stmt.options(
                selectinload(Exam.questions).selectinload(Question.sources)
            )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        *,
        user_id: uuid.UUID,
        cursor: str | None = None,
        limit: int = 20,
    ) -> tuple[list[Exam], dict[uuid.UUID, int], str | None, bool]:
        stmt = select(Exam).where(Exam.user_id == user_id)
        if cursor:
            cursor_ts, cursor_id = decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    Exam.created_at < cursor_ts,
                    and_(Exam.created_at == cursor_ts, Exam.id < cursor_id),
                )
            )
        stmt = stmt.order_by(Exam.created_at.desc(), Exam.id.desc()).limit(limit + 1)
        result = await self.session.execute(stmt)
        rows = list(result.scalars().all())
        has_more = len(rows) > limit
        items = rows[:limit]

        counts_map: dict[uuid.UUID, int] = {}
        if items:
            exam_ids = [e.id for e in items]
            counts_res = await self.session.execute(
                select(Question.exam_id, func.count(Question.id))
                .where(Question.exam_id.in_(exam_ids), Question.status == "active")
                .group_by(Question.exam_id)
            )
            counts_map = {eid: int(cnt) for eid, cnt in counts_res.all()}

        next_cursor = (
            encode_cursor(items[-1].created_at, items[-1].id) if has_more and items else None
        )
        return items, counts_map, next_cursor, has_more

    async def count_active_questions(self, *, exam_id: uuid.UUID) -> int:
        res = await self.session.execute(
            select(func.count(Question.id)).where(
                Question.exam_id == exam_id,
                Question.status == "active",
            )
        )
        return int(res.scalar_one() or 0)

    async def get_topic_names_map(
        self,
        *,
        user_id: uuid.UUID,
        topic_ids: list[uuid.UUID],
    ) -> dict[uuid.UUID, str]:
        if not topic_ids:
            return {}
        res = await self.session.execute(
            select(Topic.id, Topic.name).where(
                Topic.id.in_(topic_ids),
                Topic.user_id == user_id,
            )
        )
        return {tid: str(name) for tid, name in res.all()}

    async def get_question_for_user(
        self,
        *,
        exam_id: uuid.UUID,
        question_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[Exam, Question] | None:
        res = await self.session.execute(
            select(Exam, Question)
            .join(Question, Question.exam_id == Exam.id)
            .where(
                Exam.id == exam_id,
                Exam.user_id == user_id,
                Question.id == question_id,
            )
            .options(selectinload(Question.sources))
        )
        row = res.one_or_none()
        return (row[0], row[1]) if row is not None else None

    async def add_question_with_sources(
        self,
        *,
        question: Question,
        sources: list[QuestionSource],
    ) -> Question:
        self.session.add(question)
        await self.session.flush()
        for src in sources:
            src.question_id = question.id
        self.session.add_all(sources)
        await self.session.flush()
        return question

    async def delete_exam(self, exam: Exam) -> None:
        await self.session.delete(exam)
        await self.session.flush()

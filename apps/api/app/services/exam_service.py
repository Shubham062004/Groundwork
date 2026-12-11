from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import BadRequestError, NotFoundError
from app.core.logging import get_logger
from app.models.document import Document
from app.models.topic import Topic
from app.rag.exam_planner import plan_exam_slots
from app.repositories.exam_repository import ExamRepository
from app.schemas.exam import (
    CreateExamRequest,
    ExamDetailResponse,
    ExamListResponse,
    ExamQuestionPublicResponse,
    ExamResponse,
    ExamStatusResponse,
    QuestionOption,
    QuestionSourceResponse,
)
from app.workers.queue import enqueue_job

logger = get_logger(__name__)


class ExamService:
    """Service orchestrating exam creation, status polling, preview, and publishing."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.db = session
        self.settings = settings
        self.exams = ExamRepository(session)

    async def _validate_sources(
        self,
        *,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
        topic_ids: list[uuid.UUID],
    ) -> tuple[list[Document], list[uuid.UUID]]:
        unique_docs = list(dict.fromkeys(document_ids))
        doc_res = await self.db.execute(
            select(Document).where(
                Document.user_id == user_id,
                Document.id.in_(unique_docs),
                Document.deleted_at.is_(None),
            )
        )
        docs = list(doc_res.scalars().all())
        if len(docs) != len(unique_docs):
            raise NotFoundError(
                code="DOCUMENT_NOT_FOUND",
                message="One or more selected documents were not found",
            )
        not_ready = [d.title for d in docs if d.status != "ready"]
        if not_ready:
            raise BadRequestError(
                code="DOCUMENTS_NOT_READY",
                message="All selected documents must finish processing before generating an exam",
                details={"pending_documents": not_ready},
            )

        unique_topics = list(dict.fromkeys(topic_ids))
        if unique_topics:
            topic_res = await self.db.execute(
                select(Topic.id).where(
                    Topic.user_id == user_id,
                    Topic.id.in_(unique_topics),
                    Topic.document_id.in_(unique_docs),
                )
            )
            found_topics = {row[0] for row in topic_res.all()}
            if len(found_topics) != len(unique_topics):
                raise NotFoundError(
                    code="TOPIC_NOT_FOUND",
                    message="One or more selected topics were not found in the selected documents",
                )

        return docs, unique_topics

    async def create_exam(
        self,
        *,
        user_id: uuid.UUID,
        payload: CreateExamRequest,
        topic_weights: dict[uuid.UUID, float] | None = None,
        avoid_chunk_ids: set[uuid.UUID] | None = None,
        recommendation_id: uuid.UUID | None = None,
    ) -> ExamResponse:
        docs, validated_topics = await self._validate_sources(
            user_id=user_id,
            document_ids=payload.document_ids,
            topic_ids=payload.topic_ids,
        )

        # Verify source chunk coverage up front via planner before enqueueing background job.
        planned = await plan_exam_slots(
            self.db,
            user_id=user_id,
            document_ids=[d.id for d in docs],
            topic_ids=validated_topics or None,
            question_count=payload.question_count,
            difficulty_mix=payload.difficulty_mix.model_dump(),
            mode=payload.mode,
            topic_weights=topic_weights,
            avoid_chunk_ids=avoid_chunk_ids,
        )
        if not planned:
            raise BadRequestError(
                code="NO_SOURCE_CHUNKS",
                message="Selected documents or topics contain no indexed passages to generate questions from",
            )

        default_title = (
            f"{docs[0].title} Exam"
            if len(docs) == 1
            else f"{docs[0].title} + {len(docs) - 1} more Exam"
        )
        title = (payload.title or "").strip()[:255] or default_title[:255]

        settings_json: dict[str, Any] = {
            "document_ids": [str(d.id) for d in docs],
            "topic_ids": [str(t) for t in validated_topics],
            "question_count": payload.question_count,
            "difficulty_mix": payload.difficulty_mix.model_dump(),
            "duration_minutes": payload.duration_minutes,
            "marks_per_question": payload.marks_per_question,
            "negative_marking": payload.negative_marking,
            "recommendation_id": str(recommendation_id) if recommendation_id else None,
            "topic_weights": (
                {str(k): v for k, v in topic_weights.items()} if topic_weights else None
            ),
            "avoid_chunk_ids": [str(cid) for cid in avoid_chunk_ids] if avoid_chunk_ids else [],
        }

        report_json: dict[str, Any] = {
            "stage": "planning",
            "progress": 5,
            "requested": payload.question_count,
            "accepted": 0,
            "completed_slots": 0,
            "total_slots": len(planned),
            "rejected_by_reason": {},
        }

        exam = await self.exams.create_exam(
            user_id=user_id,
            title=title,
            mode=payload.mode,
            settings_json=settings_json,
            generation_report_json=report_json,
            status="generating",
        )
        await self.db.commit()
        await self.db.refresh(exam)

        try:
            await enqueue_job("generate_exam", str(exam.id), str(user_id))
        except Exception as exc:
            logger.error(
                "enqueue_generate_exam_failed",
                exam_id=str(exam.id),
                exc_type=type(exc).__name__,
            )
            exam.status = "failed"
            exam.generation_report_json = {
                **report_json,
                "stage": "failed",
                "error": "Background worker queue unavailable; please try again.",
            }
            await self.db.commit()
            await self.db.refresh(exam)

        dto = ExamResponse.model_validate(exam)
        dto.question_count = 0
        return dto

    async def list_exams(
        self,
        *,
        user_id: uuid.UUID,
        cursor: str | None = None,
        limit: int = 20,
    ) -> ExamListResponse:
        exams, counts_map, next_cursor, has_more = await self.exams.list_for_user(
            user_id=user_id,
            cursor=cursor,
            limit=limit,
        )
        items: list[ExamResponse] = []
        for exam in exams:
            dto = ExamResponse.model_validate(exam)
            dto.question_count = counts_map.get(exam.id, 0)
            items.append(dto)
        return ExamListResponse(items=items, next_cursor=next_cursor, has_more=has_more)

    async def get_exam_status(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ExamStatusResponse:
        exam = await self.exams.get_by_id_for_user(exam_id=exam_id, user_id=user_id)
        if exam is None:
            raise NotFoundError(code="EXAM_NOT_FOUND", message="Exam not found")
        q_count = await self.exams.count_active_questions(exam_id=exam.id)
        return ExamStatusResponse(
            id=exam.id,
            status=exam.status,
            version=exam.version,
            generation_report_json=exam.generation_report_json,
            question_count=q_count,
        )

    async def get_exam_detail(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ExamDetailResponse:
        exam = await self.exams.get_by_id_for_user(
            exam_id=exam_id,
            user_id=user_id,
            include_questions=True,
        )
        if exam is None:
            raise NotFoundError(code="EXAM_NOT_FOUND", message="Exam not found")

        active_questions = [q for q in exam.questions if q.status == "active"]
        topic_ids = [q.topic_id for q in active_questions if q.topic_id is not None]
        topic_names = await self.exams.get_topic_names_map(
            user_id=user_id,
            topic_ids=topic_ids,
        )

        question_dtos: list[ExamQuestionPublicResponse] = []
        for q in active_questions:
            sources = [
                QuestionSourceResponse(
                    id=src.id,
                    document_id=src.document_id,
                    chunk_id=src.chunk_id,
                    document_title=src.document_title_snapshot or "Source document",
                    document_available=src.document_id is not None,
                    page_start=src.page_start,
                    page_end=src.page_end,
                    supporting_quote=src.supporting_quote,
                )
                for src in q.sources
            ]
            question_dtos.append(
                ExamQuestionPublicResponse(
                    id=q.id,
                    exam_id=q.exam_id,
                    position=q.position,
                    type=q.type,
                    prompt=q.prompt,
                    options=[QuestionOption(**opt) for opt in q.options_json],
                    difficulty=q.difficulty,
                    topic_id=q.topic_id,
                    topic_name=topic_names.get(q.topic_id) if q.topic_id else None,
                    marks=q.marks,
                    status=q.status,
                    verifier_passed=q.verifier_passed,
                    sources=sources,
                )
            )

        detail = ExamDetailResponse.model_validate(exam)
        detail.question_count = len(question_dtos)
        detail.questions = question_dtos
        return detail

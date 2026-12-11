from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.core.logging import get_logger
from app.llm import LLMGateway
from app.models.document import Document
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.models.topic import Topic
from app.rag.embeddings import embed_texts_async, get_embedder
from app.rag.exam_planner import PlannedSlot, load_candidate_chunks, plan_exam_slots
from app.rag.mcq_generator import generate_verified_mcqs_batch
from app.repositories.audit_repository import AuditRepository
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
        await LLMGateway(settings=self.settings).ensure_within_budget(
            user_id=user_id,
            purpose="exam_preflight",
            record_violation=True,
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

    async def remove_question(
        self,
        *,
        exam_id: uuid.UUID,
        question_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ExamDetailResponse:
        found = await self.exams.get_question_for_user(
            exam_id=exam_id,
            question_id=question_id,
            user_id=user_id,
        )
        if found is None:
            raise NotFoundError(code="QUESTION_NOT_FOUND", message="Question not found")
        exam, question = found

        if exam.status != "draft":
            raise ConflictError(
                code="EXAM_IMMUTABLE",
                message="Questions can only be removed while the exam is in draft status",
            )
        if question.status == "removed":
            return await self.get_exam_detail(exam_id=exam_id, user_id=user_id)

        active_count = await self.exams.count_active_questions(exam_id=exam.id)
        if active_count <= 1:
            raise BadRequestError(
                code="CANNOT_REMOVE_LAST_QUESTION",
                message="An exam must retain at least one active question",
            )

        question.status = "removed"
        await self.db.commit()
        return await self.get_exam_detail(exam_id=exam_id, user_id=user_id)

    async def regenerate_question(
        self,
        *,
        exam_id: uuid.UUID,
        question_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ExamDetailResponse:
        exam = await self.exams.get_by_id_for_user(
            exam_id=exam_id,
            user_id=user_id,
            include_questions=True,
        )
        if exam is None:
            raise NotFoundError(code="EXAM_NOT_FOUND", message="Exam not found")
        if exam.status != "draft":
            raise ConflictError(
                code="EXAM_IMMUTABLE",
                message="Questions can only be regenerated while the exam is in draft status",
            )

        target_q = next((q for q in exam.questions if q.id == question_id), None)
        if target_q is None or target_q.status != "active":
            raise NotFoundError(code="QUESTION_NOT_FOUND", message="Active question not found")

        await LLMGateway(settings=self.settings).ensure_within_budget(
            user_id=user_id,
            purpose="question_regenerate_preflight",
            record_violation=True,
        )

        doc_ids = [uuid.UUID(d) for d in exam.settings_json.get("document_ids", [])]
        topic_ids = [uuid.UUID(t) for t in exam.settings_json.get("topic_ids", [])]
        marks_per_question = float(exam.settings_json.get("marks_per_question", target_q.marks))

        used_chunk_ids: set[uuid.UUID] = set()
        other_prompts: list[str] = []
        for q in exam.questions:
            for src in q.sources:
                if src.chunk_id is not None:
                    used_chunk_ids.add(src.chunk_id)
            if q.status == "active" and q.id != target_q.id:
                other_prompts.append(q.prompt)

        scoped_topics = [target_q.topic_id] if target_q.topic_id else (topic_ids or None)
        candidates = await load_candidate_chunks(
            self.db,
            user_id=user_id,
            document_ids=doc_ids,
            topic_ids=scoped_topics,
        )
        if not candidates and target_q.topic_id is not None:
            candidates = await load_candidate_chunks(
                self.db,
                user_id=user_id,
                document_ids=doc_ids,
                topic_ids=topic_ids or None,
            )

        fresh_candidates = [c for c in candidates if c.chunk_id not in used_chunk_ids]
        pool = fresh_candidates or candidates
        if not pool:
            raise BadRequestError(
                code="NO_SOURCE_CHUNKS",
                message="No source passages are available to regenerate this question",
            )

        embedder = get_embedder(self.settings)
        existing_embeddings = (
            await embed_texts_async(embedder, other_prompts) if other_prompts else []
        )

        # Try up to 3 fresh chunks for this slot.
        difficulty = target_q.difficulty if target_q.difficulty in {"easy", "medium", "hard"} else "medium"
        accepted = []
        for attempt_idx in range(min(3, len(pool))):
            chosen_chunk = pool[attempt_idx]
            slot = PlannedSlot(
                slot_index=target_q.position,
                topic_id=target_q.topic_id or chosen_chunk.topic_id,
                topic_name=chosen_chunk.topic_name,
                difficulty=difficulty,  # type: ignore[arg-type]
                chunks=[chosen_chunk],
            )
            batch_ok, _, _ = await generate_verified_mcqs_batch(
                settings=self.settings,
                user_id=user_id,
                exam_id=exam.id,
                slots=[slot],
                existing_prompt_embeddings=existing_embeddings,
                embedder=embedder,
            )
            if batch_ok:
                accepted = batch_ok
                break

        if not accepted:
            raise BadRequestError(
                code="REGENERATION_FAILED",
                message="Could not verify a new replacement question for this slot; please try again",
            )

        replacement = accepted[0]
        target_q.status = "removed"
        new_q = Question(
            exam_id=exam.id,
            position=target_q.position,
            type="mcq",
            prompt=replacement.prompt,
            options_json=replacement.options,
            answer_key_json={"correct_key": replacement.correct_key},
            explanation=replacement.explanation,
            difficulty=replacement.difficulty,
            topic_id=replacement.topic_id,
            marks=marks_per_question,
            status="active",
            generator_model=replacement.generator_model,
            prompt_version=replacement.prompt_version,
            verifier_passed=replacement.verifier_passed,
        )
        new_sources = [
            QuestionSource(
                document_id=src.document_id,
                chunk_id=src.chunk_id,
                document_title_snapshot=src.document_title[:255],
                page_start=src.page_start,
                page_end=src.page_end,
                supporting_quote=replacement.supporting_quote,
            )
            for src in replacement.sources
        ]
        await self.exams.add_question_with_sources(question=new_q, sources=new_sources)
        exam.version = exam.version + 1
        await self.db.commit()
        return await self.get_exam_detail(exam_id=exam_id, user_id=user_id)

    async def publish_exam(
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
        if exam.status == "published":
            return await self.get_exam_detail(exam_id=exam_id, user_id=user_id)
        if exam.status != "draft":
            raise ConflictError(
                code="EXAM_NOT_READY_TO_PUBLISH",
                message=f"Cannot publish an exam in '{exam.status}' state",
            )

        active_questions = [q for q in exam.questions if q.status == "active"]
        if not active_questions:
            raise BadRequestError(
                code="NO_ACTIVE_QUESTIONS",
                message="An exam must contain at least one active question before publishing",
            )

        # Normalize contiguous 1-based positions when publishing.
        for pos, question in enumerate(active_questions, start=1):
            question.position = pos

        exam.status = "published"
        exam.version = exam.version + 1
        exam.published_at = datetime.now(UTC)
        await AuditRepository(self.db).record(
            user_id=user_id,
            event_type="exam.published",
            entity_type="exam",
            entity_id=exam.id,
            metadata_json={"version": exam.version, "question_count": len(active_questions)},
        )
        await self.db.commit()
        return await self.get_exam_detail(exam_id=exam_id, user_id=user_id)

    async def delete_exam(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        exam = await self.exams.get_by_id_for_user(exam_id=exam_id, user_id=user_id)
        if exam is None:
            raise NotFoundError(code="EXAM_NOT_FOUND", message="Exam not found")
        await self.exams.delete_exam(exam)
        await self.db.commit()

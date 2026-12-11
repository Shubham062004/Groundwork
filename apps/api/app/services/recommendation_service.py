from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import ConflictError, NotFoundError
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.exam import Exam
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.models.recommendation import Recommendation
from app.models.topic import Topic
from app.models.topic_mastery import TopicMastery
from app.schemas.exam import CreateExamRequest, DifficultyMix, ExamResponse
from app.schemas.progress import TopicPassagePreview
from app.schemas.recommendation import RecommendationResponse
from app.services.exam_service import ExamService
from app.services.mastery import recompute_user_topic_mastery

MAX_ACTIVE_RECOMMENDATIONS = 3


def compute_recommendation_priority(*, mastery: float, n_questions: int) -> float:
    """Rank 'Needs revision' topics by (1 - mastery) * min(1, n_questions / 10)."""
    return round((1.0 - mastery) * min(1.0, n_questions / 10.0), 4)


async def sync_recommendations_for_user(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    completed_recommendation_id: uuid.UUID | None = None,
    practice_exam_id: uuid.UUID | None = None,
) -> list[Recommendation]:
    """Refresh max-3 active recommendations from current topic mastery and finalize completed practice."""
    mastery_rows = await recompute_user_topic_mastery(session, user_id=user_id)
    mastery_by_tid = {m.topic_id: m for m in mastery_rows}

    existing_res = await session.execute(
        select(Recommendation).where(Recommendation.user_id == user_id)
    )
    existing_all = list(existing_res.scalars().all())
    active_by_tid = {r.topic_id: r for r in existing_all if r.status == "active"}
    dismissed_tids = {r.topic_id for r in existing_all if r.status == "dismissed"}

    # Complete explicitly practiced recommendation and capture before/after mastery change.
    if completed_recommendation_id is not None:
        target_rec = next((r for r in existing_all if r.id == completed_recommendation_id), None)
        if target_rec is not None:
            m = mastery_by_tid.get(target_rec.topic_id)
            updated_reason = dict(target_rec.reason_json)
            if "mastery_before" not in updated_reason:
                updated_reason["mastery_before"] = updated_reason.get("mastery")
            updated_reason["mastery_after"] = m.mastery if m else updated_reason.get("mastery")
            if practice_exam_id is not None:
                updated_reason["practice_exam_id"] = str(practice_exam_id)
            target_rec.reason_json = updated_reason
            target_rec.status = "completed"
            active_by_tid.pop(target_rec.topic_id, None)

    weak_candidates = [
        m for m in mastery_rows if m.label == "needs_revision" and m.topic_id not in dismissed_tids
    ]
    weak_candidates.sort(
        key=lambda m: compute_recommendation_priority(
            mastery=m.mastery,
            n_questions=m.n_questions,
        ),
        reverse=True,
    )
    top_weak = weak_candidates[:MAX_ACTIVE_RECOMMENDATIONS]
    top_tids = {m.topic_id for m in top_weak}

    # Mark active recommendations whose topics improved out of needs_revision or dropped out of top-3
    for tid, rec in list(active_by_tid.items()):
        m = mastery_by_tid.get(tid)
        if m is not None and m.label != "needs_revision":
            updated_reason = dict(rec.reason_json)
            updated_reason.setdefault("mastery_before", updated_reason.get("mastery"))
            updated_reason["mastery_after"] = m.mastery
            rec.reason_json = updated_reason
            rec.status = "completed"
        elif tid not in top_tids:
            rec.status = "dismissed"

    for m in top_weak:
        priority = compute_recommendation_priority(mastery=m.mastery, n_questions=m.n_questions)
        reason_payload = {
            "mastery": m.mastery,
            "n_questions": m.n_questions,
            "n_attempts": m.n_attempts,
            "priority_score": priority,
            "mastery_before": m.mastery,
        }
        if m.topic_id in active_by_tid:
            rec = active_by_tid[m.topic_id]
            merged_reason = dict(rec.reason_json)
            merged_reason.update(reason_payload)
            rec.reason_json = merged_reason
        else:
            session.add(
                Recommendation(
                    user_id=user_id,
                    topic_id=m.topic_id,
                    kind="weak_topic_practice",
                    reason_json=reason_payload,
                    status="active",
                )
            )

    await session.flush()
    res = await session.execute(
        select(Recommendation)
        .where(Recommendation.user_id == user_id)
        .order_by(Recommendation.updated_at.desc())
    )
    return list(res.scalars().all())


class RecommendationService:
    """Service managing adaptive recommendations, 3-passage reviews, and 70/30 practice exams."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.db = session
        self.settings = settings

    async def list_recommendations(
        self,
        *,
        user_id: uuid.UUID,
        include_completed: bool = False,
    ) -> list[RecommendationResponse]:
        statuses = ["active", "completed"] if include_completed else ["active"]
        res = await self.db.execute(
            select(Recommendation, Topic, Document.title)
            .join(Topic, Recommendation.topic_id == Topic.id)
            .join(Document, Topic.document_id == Document.id)
            .where(
                Recommendation.user_id == user_id,
                Recommendation.status.in_(statuses),
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
            .order_by(Recommendation.updated_at.desc())
        )
        rows = res.all()
        if not rows and not include_completed:
            return []

        topic_ids = [topic.id for _, topic, _ in rows]
        passages_by_tid: dict[uuid.UUID, list[TopicPassagePreview]] = {}
        if topic_ids:
            chunks_res = await self.db.execute(
                select(Chunk, Document.title)
                .join(Document, Chunk.document_id == Document.id)
                .where(
                    Chunk.user_id == user_id,
                    Chunk.topic_id.in_(topic_ids),
                    Document.deleted_at.is_(None),
                )
                .order_by(Chunk.chunk_index.asc())
            )
            for chunk, doc_title in chunks_res.all():
                if chunk.topic_id is None:
                    continue
                bucket = passages_by_tid.setdefault(chunk.topic_id, [])
                if len(bucket) < 3:
                    collapsed = " ".join(chunk.text.split())
                    excerpt = (
                        collapsed if len(collapsed) <= 320 else collapsed[:319].rstrip() + "…"
                    )
                    bucket.append(
                        TopicPassagePreview(
                            chunk_id=chunk.id,
                            document_id=chunk.document_id,
                            document_title=str(doc_title),
                            page_start=chunk.page_start,
                            page_end=chunk.page_end,
                            excerpt=excerpt,
                            extraction_method=chunk.extraction_method,
                        )
                    )

        dtos: list[RecommendationResponse] = []
        for rec, topic, doc_title in rows:
            reason = rec.reason_json or {}
            practice_exam_raw = reason.get("practice_exam_id")
            dtos.append(
                RecommendationResponse(
                    id=rec.id,
                    topic_id=topic.id,
                    topic_name=topic.name,
                    document_id=topic.document_id,
                    document_title=str(doc_title),
                    kind=rec.kind,
                    status=rec.status,
                    priority_score=float(reason.get("priority_score", 0.0)),
                    mastery=float(reason.get("mastery", 0.5)),
                    n_questions=int(reason.get("n_questions", 0)),
                    n_attempts=int(reason.get("n_attempts", 0)),
                    mastery_before=(
                        float(reason["mastery_before"])
                        if reason.get("mastery_before") is not None
                        else None
                    ),
                    mastery_after=(
                        float(reason["mastery_after"])
                        if reason.get("mastery_after") is not None
                        else None
                    ),
                    practice_exam_id=(
                        uuid.UUID(str(practice_exam_raw)) if practice_exam_raw else None
                    ),
                    reason_json=reason,
                    review_passages=passages_by_tid.get(topic.id, []),
                    created_at=rec.created_at,
                    updated_at=rec.updated_at,
                )
            )
        dtos.sort(
            key=lambda d: (0 if d.status == "active" else 1, -d.priority_score),
        )
        return dtos[:5] if include_completed else dtos[:MAX_ACTIVE_RECOMMENDATIONS]

    async def dismiss_recommendation(
        self,
        *,
        recommendation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        res = await self.db.execute(
            select(Recommendation).where(
                Recommendation.id == recommendation_id,
                Recommendation.user_id == user_id,
            )
        )
        rec = res.scalar_one_or_none()
        if rec is None:
            raise NotFoundError(
                code="RECOMMENDATION_NOT_FOUND",
                message="Recommendation not found",
            )
        rec.status = "dismissed"
        await self.db.commit()

    async def create_practice_exam(
        self,
        *,
        recommendation_id: uuid.UUID,
        user_id: uuid.UUID,
        question_count: int = 8,
        duration_minutes: int | None = 15,
    ) -> ExamResponse:
        res = await self.db.execute(
            select(Recommendation, Topic, Document)
            .join(Topic, Recommendation.topic_id == Topic.id)
            .join(Document, Topic.document_id == Document.id)
            .where(
                Recommendation.id == recommendation_id,
                Recommendation.user_id == user_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
        )
        row = res.one_or_none()
        if row is None:
            raise NotFoundError(
                code="RECOMMENDATION_NOT_FOUND",
                message="Recommendation not found",
            )
        rec, target_topic, target_doc = row
        if target_doc.status != "ready":
            raise ConflictError(
                code="DOCUMENT_NOT_READY",
                message="Source document for this recommendation is not ready",
            )

        # Gather all ready documents and topics for 70% target topic + 30% mixed review
        docs_res = await self.db.execute(
            select(Document.id).where(
                Document.user_id == user_id,
                Document.status == "ready",
                Document.deleted_at.is_(None),
            )
        )
        ready_doc_ids = [r[0] for r in docs_res.all()]

        topics_res = await self.db.execute(
            select(Topic.id).where(
                Topic.user_id == user_id,
                Topic.document_id.in_(ready_doc_ids),
            )
        )
        all_topic_ids = [r[0] for r in topics_res.all()]
        other_topic_ids = [tid for tid in all_topic_ids if tid != target_topic.id]

        topic_weights: dict[uuid.UUID, float] = {target_topic.id: 0.70}
        if other_topic_ids:
            per_other = 0.30 / len(other_topic_ids)
            for tid in other_topic_ids:
                topic_weights[tid] = per_other
        else:
            topic_weights[target_topic.id] = 1.0

        # Avoid chunks already used in this student's previous questions where possible
        used_res = await self.db.execute(
            select(QuestionSource.chunk_id)
            .join(Question, QuestionSource.question_id == Question.id)
            .join(Exam, Question.exam_id == Exam.id)
            .where(
                Exam.user_id == user_id,
                QuestionSource.chunk_id.is_not(None),
            )
        )
        avoid_chunk_ids = {cid for (cid,) in used_res.all() if cid is not None}

        # Snapshot current mastery before starting practice
        mastery_res = await self.db.execute(
            select(TopicMastery.mastery).where(
                TopicMastery.user_id == user_id,
                TopicMastery.topic_id == target_topic.id,
            )
        )
        current_mastery = mastery_res.scalar_one_or_none()
        if current_mastery is not None:
            reason_copy = dict(rec.reason_json)
            reason_copy["mastery_before"] = float(current_mastery)
            rec.reason_json = reason_copy

        exam_service = ExamService(self.db, self.settings)
        exam = await exam_service.create_exam(
            user_id=user_id,
            payload=CreateExamRequest(
                title=f"Practice: {target_topic.name}",
                document_ids=ready_doc_ids,
                topic_ids=[],
                question_count=question_count,
                difficulty_mix=DifficultyMix(easy=30, medium=50, hard=20),
                duration_minutes=duration_minutes,
                marks_per_question=1.0,
                negative_marking=False,
                mode="practice",
            ),
            topic_weights=topic_weights,
            avoid_chunk_ids=avoid_chunk_ids,
            recommendation_id=rec.id,
        )

        # Link practice_exam_id onto recommendation metadata
        reason_updated = dict(rec.reason_json)
        reason_updated["practice_exam_id"] = str(exam.id)
        rec.reason_json = reason_updated
        await self.db.commit()
        return exam

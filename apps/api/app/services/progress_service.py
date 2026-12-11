from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundError
from app.models.attempt_answer import AttemptAnswer
from app.models.chat_session import ChatSession
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.exam import Exam
from app.models.exam_attempt import ExamAttempt
from app.models.question import Question
from app.models.topic import Topic
from app.models.topic_mastery import TopicMastery
from app.schemas.exam import QuestionSourceResponse
from app.schemas.progress import (
    AttemptTrendPoint,
    NextStepAction,
    ProgressOverviewResponse,
    RecentChatItem,
    RecentDocumentItem,
    RecentExamItem,
    TopicMasteryDetailResponse,
    TopicMasteryItemResponse,
    TopicMistakeResponse,
    TopicPassagePreview,
)
from app.services.recommendation_service import sync_recommendations_for_user


def _make_excerpt(text: str, max_chars: int = 320) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1].rstrip() + "…"


class ProgressService:
    """Service providing explainable topic mastery, score trends, and dashboard overview."""

    def __init__(self, session: AsyncSession) -> None:
        self.db = session

    async def _ensure_mastery_fresh(self, *, user_id: uuid.UUID) -> list[TopicMastery]:
        mastery_res = await self.db.execute(
            select(TopicMastery).where(TopicMastery.user_id == user_id)
        )
        rows = list(mastery_res.scalars().all())
        if rows:
            return rows

        # Recompute lazily if user has completed attempts but worker has not synced yet.
        has_attempt_res = await self.db.execute(
            select(ExamAttempt.id)
            .where(
                ExamAttempt.user_id == user_id,
                ExamAttempt.status.in_(["submitted", "expired"]),
            )
            .limit(1)
        )
        if has_attempt_res.scalar_one_or_none() is not None:
            await sync_recommendations_for_user(self.db, user_id=user_id)
            await self.db.commit()
            refreshed = await self.db.execute(
                select(TopicMastery).where(TopicMastery.user_id == user_id)
            )
            rows = list(refreshed.scalars().all())
        return rows

    async def _compute_topic_accuracy_map(self, *, user_id: uuid.UUID) -> dict[uuid.UUID, float]:
        res = await self.db.execute(
            select(Question.topic_id, AttemptAnswer.is_correct)
            .select_from(ExamAttempt)
            .join(Exam, ExamAttempt.exam_id == Exam.id)
            .join(Question, Question.exam_id == Exam.id)
            .outerjoin(
                AttemptAnswer,
                (AttemptAnswer.attempt_id == ExamAttempt.id)
                & (AttemptAnswer.question_id == Question.id),
            )
            .where(
                ExamAttempt.user_id == user_id,
                ExamAttempt.status.in_(["submitted", "expired"]),
                Question.status == "active",
                Question.topic_id.is_not(None),
            )
        )
        counts: dict[uuid.UUID, list[int]] = {}
        for topic_id, is_correct in res.all():
            if topic_id is None:
                continue
            bucket = counts.setdefault(topic_id, [0, 0])
            bucket[1] += 1
            if is_correct:
                bucket[0] += 1
        return {
            tid: round(correct / total, 4)
            for tid, (correct, total) in counts.items()
            if total > 0
        }

    async def list_topics_progress(self, *, user_id: uuid.UUID) -> list[TopicMasteryItemResponse]:
        mastery_rows = await self._ensure_mastery_fresh(user_id=user_id)
        mastery_by_tid = {m.topic_id: m for m in mastery_rows}
        accuracy_map = await self._compute_topic_accuracy_map(user_id=user_id)

        topics_res = await self.db.execute(
            select(Topic, Document.title)
            .join(Document, Topic.document_id == Document.id)
            .where(
                Topic.user_id == user_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
            .order_by(Document.created_at.desc(), Topic.order_index.asc())
        )

        items: list[TopicMasteryItemResponse] = []
        for topic, doc_title in topics_res.all():
            m = mastery_by_tid.get(topic.id)
            items.append(
                TopicMasteryItemResponse(
                    topic_id=topic.id,
                    topic_name=topic.name,
                    document_id=topic.document_id,
                    document_title=str(doc_title),
                    alpha=m.alpha if m else 1.0,
                    beta=m.beta if m else 1.0,
                    n_questions=m.n_questions if m else 0,
                    n_attempts=m.n_attempts if m else 0,
                    accuracy=accuracy_map.get(topic.id),
                    mastery=m.mastery if m else 0.5,
                    label=m.label if m else "not_enough_data",
                    trend_direction=m.trend_direction if m else "flat",
                    trend_delta=m.trend_delta if m else 0.0,
                    last_practiced_at=m.last_practiced_at if m else None,
                )
            )
        return items

    async def get_topic_detail(
        self,
        *,
        user_id: uuid.UUID,
        topic_id: uuid.UUID,
    ) -> TopicMasteryDetailResponse:
        topic_res = await self.db.execute(
            select(Topic, Document.title)
            .join(Document, Topic.document_id == Document.id)
            .where(
                Topic.id == topic_id,
                Topic.user_id == user_id,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
        )
        row = topic_res.one_or_none()
        if row is None:
            raise NotFoundError(code="TOPIC_NOT_FOUND", message="Topic not found")
        topic, doc_title = row

        mastery_rows = await self._ensure_mastery_fresh(user_id=user_id)
        m = next((item for item in mastery_rows if item.topic_id == topic.id), None)
        accuracy_map = await self._compute_topic_accuracy_map(user_id=user_id)

        # Fetch recent mistakes on this topic
        attempts_res = await self.db.execute(
            select(ExamAttempt)
            .where(
                ExamAttempt.user_id == user_id,
                ExamAttempt.status.in_(["submitted", "expired"]),
            )
            .options(
                selectinload(ExamAttempt.answers),
                selectinload(ExamAttempt.exam)
                .selectinload(Exam.questions)
                .selectinload(Question.sources),
            )
            .order_by(ExamAttempt.submitted_at.desc(), ExamAttempt.created_at.desc())
            .limit(20)
        )

        recent_mistakes: list[TopicMistakeResponse] = []
        for attempt in attempts_res.scalars().all():
            answers_by_qid = {a.question_id: a for a in attempt.answers}
            for q in attempt.exam.questions:
                if q.status != "active" or q.topic_id != topic.id:
                    continue
                ans = answers_by_qid.get(q.id)
                is_correct = bool(ans.is_correct) if ans and ans.is_correct is not None else False
                if is_correct:
                    continue
                selected_key = (
                    str(ans.selected_json.get("key")) if ans and ans.selected_json else None
                )
                correct_key = str(q.answer_key_json.get("correct_key", ""))
                sources = [
                    QuestionSourceResponse(
                        id=src.id,
                        document_id=src.document_id,
                        chunk_id=src.chunk_id,
                        document_title=src.document_title_snapshot or "Source document deleted",
                        document_available=src.document_id is not None,
                        page_start=src.page_start,
                        page_end=src.page_end,
                        supporting_quote=src.supporting_quote,
                    )
                    for src in q.sources
                ]
                recent_mistakes.append(
                    TopicMistakeResponse(
                        attempt_id=attempt.id,
                        exam_id=attempt.exam_id,
                        exam_title=attempt.exam.title,
                        question_id=q.id,
                        prompt=q.prompt,
                        selected_key=selected_key,
                        correct_key=correct_key,
                        explanation=q.explanation,
                        submitted_at=attempt.submitted_at or attempt.created_at,
                        sources=sources,
                    )
                )
                if len(recent_mistakes) >= 10:
                    break
            if len(recent_mistakes) >= 10:
                break

        # Top 3 source passages from this topic for direct revision
        chunks_res = await self.db.execute(
            select(Chunk)
            .where(
                Chunk.user_id == user_id,
                Chunk.topic_id == topic.id,
            )
            .order_by(Chunk.chunk_index.asc())
            .limit(3)
        )
        source_passages = [
            TopicPassagePreview(
                chunk_id=c.id,
                document_id=c.document_id,
                document_title=str(doc_title),
                page_start=c.page_start,
                page_end=c.page_end,
                excerpt=_make_excerpt(c.text, 360),
                extraction_method=c.extraction_method,
            )
            for c in chunks_res.scalars().all()
        ]

        return TopicMasteryDetailResponse(
            topic_id=topic.id,
            topic_name=topic.name,
            document_id=topic.document_id,
            document_title=str(doc_title),
            alpha=m.alpha if m else 1.0,
            beta=m.beta if m else 1.0,
            n_questions=m.n_questions if m else 0,
            n_attempts=m.n_attempts if m else 0,
            accuracy=accuracy_map.get(topic.id),
            mastery=m.mastery if m else 0.5,
            label=m.label if m else "not_enough_data",
            trend_direction=m.trend_direction if m else "flat",
            trend_delta=m.trend_delta if m else 0.0,
            last_practiced_at=m.last_practiced_at if m else None,
            recent_mistakes=recent_mistakes,
            source_passages=source_passages,
        )

    async def get_overview(
        self,
        *,
        user_id: uuid.UUID,
        top_recommendation: tuple[uuid.UUID, str, str] | None = None,
    ) -> ProgressOverviewResponse:
        docs_res = await self.db.execute(
            select(Document)
            .where(Document.user_id == user_id, Document.deleted_at.is_(None))
            .order_by(Document.created_at.desc())
        )
        all_docs = list(docs_res.scalars().all())
        ready_docs = [d for d in all_docs if d.status == "ready"]

        exams_res = await self.db.execute(
            select(Exam).where(Exam.user_id == user_id).order_by(Exam.created_at.desc())
        )
        all_exams = list(exams_res.scalars().all())

        q_counts_map: dict[uuid.UUID, int] = {}
        if all_exams:
            q_counts_res = await self.db.execute(
                select(Question.exam_id, func.count(Question.id))
                .where(
                    Question.exam_id.in_([e.id for e in all_exams[:5]]),
                    Question.status == "active",
                )
                .group_by(Question.exam_id)
            )
            q_counts_map = {eid: int(cnt) for eid, cnt in q_counts_res.all()}

        attempts_res = await self.db.execute(
            select(ExamAttempt, Exam.title)
            .join(Exam, ExamAttempt.exam_id == Exam.id)
            .where(ExamAttempt.user_id == user_id)
            .order_by(ExamAttempt.created_at.desc())
        )
        all_attempts = attempts_res.all()

        in_progress = next(
            ((att, title) for att, title in all_attempts if att.status == "in_progress"),
            None,
        )
        completed = [
            (att, title)
            for att, title in all_attempts
            if att.status in {"submitted", "expired"}
        ]

        trend_points: list[AttemptTrendPoint] = []
        for att, exam_title in reversed(completed[:15]):
            score_val = float(att.score or 0.0)
            max_val = float(att.max_score or 0.0)
            pct = round((score_val / max_val) * 100.0, 2) if max_val > 0 else 0.0
            trend_points.append(
                AttemptTrendPoint(
                    attempt_id=att.id,
                    exam_id=att.exam_id,
                    exam_title=str(exam_title),
                    percentage=pct,
                    score=score_val,
                    max_score=max_val,
                    submitted_at=att.submitted_at or att.created_at,
                )
            )

        avg_pct = (
            round(sum(p.percentage for p in trend_points) / len(trend_points), 1)
            if trend_points
            else None
        )

        topic_items = await self.list_topics_progress(user_id=user_id)
        strong_n = sum(1 for t in topic_items if t.label == "strong")
        dev_n = sum(1 for t in topic_items if t.label == "developing")
        rev_n = sum(1 for t in topic_items if t.label == "needs_revision")
        nodata_n = sum(1 for t in topic_items if t.label == "not_enough_data")

        chats_res = await self.db.execute(
            select(ChatSession)
            .where(ChatSession.user_id == user_id)
            .order_by(ChatSession.updated_at.desc())
            .limit(3)
        )
        recent_chats = [
            RecentChatItem(id=c.id, title=c.title, updated_at=c.updated_at)
            for c in chats_res.scalars().all()
        ]

        # Single "next step" priority order (Section 13):
        # 1. Resume in-progress attempt
        # 2. Top active recommendation
        # 3. Take first exam on a ready document
        # 4. Upload a document
        if in_progress is not None:
            att, ex_title = in_progress
            next_step = NextStepAction(
                kind="resume_attempt",
                title=f"Resume {ex_title}",
                description="You have an unfinished exam attempt in progress.",
                cta_label="Resume attempt",
                href=f"/attempts/{att.id}",
            )
        elif top_recommendation is not None:
            rec_id, rec_topic_name, rec_desc = top_recommendation
            next_step = NextStepAction(
                kind="practice_recommendation",
                title=f"Revise {rec_topic_name}",
                description=rec_desc,
                cta_label="View recommendation",
                href="/progress",
                recommendation_id=rec_id,
            )
        elif ready_docs and not completed:
            first_doc = ready_docs[0]
            next_step = NextStepAction(
                kind="take_first_exam",
                title=f"Take a diagnostic exam on {first_doc.title}",
                description="Generate a 10-question exam to benchmark your baseline mastery.",
                cta_label="Generate first exam",
                href=f"/exams/new?doc={first_doc.id}",
            )
        elif ready_docs:
            first_doc = ready_docs[0]
            next_step = NextStepAction(
                kind="take_first_exam",
                title=f"Practice {first_doc.title}",
                description="Build another exam to deepen evidence across your topics.",
                cta_label="Create exam",
                href=f"/exams/new?doc={first_doc.id}",
            )
        else:
            next_step = NextStepAction(
                kind="upload_document",
                title="Upload your first study PDF",
                description="Add lecture notes or textbook chapters to unlock grounded Q&A and MCQs.",
                cta_label="Upload PDF",
                href="/",
            )

        return ProgressOverviewResponse(
            total_documents=len(all_docs),
            ready_documents=len(ready_docs),
            total_exams=len(all_exams),
            completed_attempts=len(completed),
            average_percentage=avg_pct,
            topics_strong=strong_n,
            topics_developing=dev_n,
            topics_needs_revision=rev_n,
            topics_not_enough_data=nodata_n,
            next_step=next_step,
            in_progress_attempt_id=in_progress[0].id if in_progress else None,
            in_progress_exam_title=str(in_progress[1]) if in_progress else None,
            score_trend=trend_points,
            recent_documents=[
                RecentDocumentItem(
                    id=d.id,
                    title=d.title,
                    status=d.status,
                    page_count=d.page_count,
                    created_at=d.created_at,
                )
                for d in all_docs[:5]
            ],
            recent_exams=[
                RecentExamItem(
                    id=e.id,
                    title=e.title,
                    status=e.status,
                    mode=e.mode,
                    question_count=q_counts_map.get(
                        e.id,
                        int(e.settings_json.get("question_count", 0)),
                    ),
                    created_at=e.created_at,
                )
                for e in all_exams[:5]
            ],
            recent_chats=recent_chats,
        )

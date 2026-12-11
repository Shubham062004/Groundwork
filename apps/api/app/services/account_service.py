from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import UnauthorizedError
from app.core.logging import get_logger
from app.core.security import verify_password
from app.models.chat_session import ChatSession
from app.models.document import Document
from app.models.exam import Exam
from app.models.exam_attempt import ExamAttempt
from app.models.question import Question
from app.models.recommendation import Recommendation
from app.models.topic import Topic
from app.models.topic_mastery import TopicMastery
from app.models.user import User
from app.repositories.audit_repository import AuditRepository
from app.storage import Storage

logger = get_logger(__name__)


class AccountService:
    """Service handling account JSON data export and complete account deletion."""

    def __init__(self, session: AsyncSession, storage: Storage) -> None:
        self.db = session
        self.storage = storage
        self.audits = AuditRepository(session)

    async def export_user_data(self, *, user: User) -> dict[str, Any]:
        """Build a full JSON export of all data owned by the authenticated user."""
        await self.audits.record(
            user_id=user.id,
            event_type="account.exported",
            entity_type="user",
            entity_id=user.id,
        )
        await self.db.commit()

        docs_res = await self.db.execute(
            select(Document)
            .where(Document.user_id == user.id, Document.deleted_at.is_(None))
            .order_by(Document.created_at.asc())
        )
        documents = list(docs_res.scalars().all())

        topics_res = await self.db.execute(
            select(Topic).where(Topic.user_id == user.id).order_by(Topic.order_index.asc())
        )
        topics = list(topics_res.scalars().all())

        chats_res = await self.db.execute(
            select(ChatSession)
            .where(ChatSession.user_id == user.id)
            .options(selectinload(ChatSession.messages))
            .order_by(ChatSession.created_at.asc())
        )
        chats = list(chats_res.scalars().all())

        exams_res = await self.db.execute(
            select(Exam)
            .where(Exam.user_id == user.id)
            .options(selectinload(Exam.questions).selectinload(Question.sources))
            .order_by(Exam.created_at.asc())
        )
        exams = list(exams_res.scalars().all())

        attempts_res = await self.db.execute(
            select(ExamAttempt)
            .where(ExamAttempt.user_id == user.id)
            .options(selectinload(ExamAttempt.answers))
            .order_by(ExamAttempt.created_at.asc())
        )
        attempts = list(attempts_res.scalars().all())

        mastery_res = await self.db.execute(
            select(TopicMastery).where(TopicMastery.user_id == user.id)
        )
        mastery_rows = list(mastery_res.scalars().all())

        recs_res = await self.db.execute(
            select(Recommendation).where(Recommendation.user_id == user.id)
        )
        recs = list(recs_res.scalars().all())

        audit_rows = await self.audits.list_for_user(user_id=user.id, limit=500)

        return {
            "exported_at": datetime.now(UTC).isoformat(),
            "user": {
                "id": str(user.id),
                "name": user.name,
                "email": user.email,
                "role": user.role,
                "status": user.status,
                "created_at": user.created_at.isoformat(),
            },
            "documents": [
                {
                    "id": str(d.id),
                    "title": d.title,
                    "original_filename": d.original_filename,
                    "size_bytes": d.size_bytes,
                    "page_count": d.page_count,
                    "status": d.status,
                    "ocr_page_count": d.ocr_page_count,
                    "ocr_warning": d.ocr_warning,
                    "created_at": d.created_at.isoformat(),
                }
                for d in documents
            ],
            "topics": [
                {
                    "id": str(t.id),
                    "document_id": str(t.document_id),
                    "name": t.name,
                    "slug": t.slug,
                    "source": t.source,
                }
                for t in topics
            ],
            "chat_sessions": [
                {
                    "id": str(c.id),
                    "title": c.title,
                    "document_ids": [str(did) for did in c.document_ids],
                    "created_at": c.created_at.isoformat(),
                    "messages": [
                        {
                            "id": str(m.id),
                            "role": m.role,
                            "content": m.content,
                            "status": m.status,
                            "citations": m.citations_json,
                            "created_at": m.created_at.isoformat(),
                        }
                        for m in c.messages
                    ],
                }
                for c in chats
            ],
            "exams": [
                {
                    "id": str(e.id),
                    "title": e.title,
                    "mode": e.mode,
                    "status": e.status,
                    "version": e.version,
                    "settings": e.settings_json,
                    "created_at": e.created_at.isoformat(),
                    "questions": [
                        {
                            "id": str(q.id),
                            "position": q.position,
                            "prompt": q.prompt,
                            "options": q.options_json,
                            "answer_key": q.answer_key_json,
                            "explanation": q.explanation,
                            "difficulty": q.difficulty,
                            "topic_id": str(q.topic_id) if q.topic_id else None,
                            "sources": [
                                {
                                    "document_title": s.document_title_snapshot,
                                    "page_start": s.page_start,
                                    "page_end": s.page_end,
                                    "supporting_quote": s.supporting_quote,
                                }
                                for s in q.sources
                            ],
                        }
                        for q in e.questions
                        if q.status == "active"
                    ],
                }
                for e in exams
            ],
            "attempts": [
                {
                    "id": str(a.id),
                    "exam_id": str(a.exam_id),
                    "status": a.status,
                    "started_at": a.started_at.isoformat(),
                    "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
                    "score": a.score,
                    "max_score": a.max_score,
                    "answers": [
                        {
                            "question_id": str(ans.question_id),
                            "selected": ans.selected_json,
                            "flagged": ans.flagged,
                            "is_correct": ans.is_correct,
                            "marks_awarded": ans.marks_awarded,
                        }
                        for ans in a.answers
                    ],
                }
                for a in attempts
            ],
            "topic_mastery": [
                {
                    "topic_id": str(tm.topic_id),
                    "mastery": tm.mastery,
                    "label": tm.label,
                    "n_questions": tm.n_questions,
                    "n_attempts": tm.n_attempts,
                    "last_practiced_at": (
                        tm.last_practiced_at.isoformat() if tm.last_practiced_at else None
                    ),
                }
                for tm in mastery_rows
            ],
            "recommendations": [
                {
                    "id": str(r.id),
                    "topic_id": str(r.topic_id),
                    "status": r.status,
                    "reason": r.reason_json,
                }
                for r in recs
            ],
            "audit_events": [
                {
                    "id": str(ev.id),
                    "event_type": ev.event_type,
                    "entity_type": ev.entity_type,
                    "entity_id": str(ev.entity_id) if ev.entity_id else None,
                    "metadata": ev.metadata_json,
                    "created_at": ev.created_at.isoformat(),
                }
                for ev in audit_rows
            ],
        }

    async def delete_account(
        self,
        *,
        user: User,
        confirm_password: str | None = None,
    ) -> None:
        """Hard-delete all database rows and stored PDF files owned by the user."""
        if confirm_password is not None and not verify_password(user.password_hash, confirm_password):
            raise UnauthorizedError(
                code="INVALID_PASSWORD",
                message="Current password confirmation failed",
            )

        user_id = user.id
        docs_res = await self.db.execute(
            select(Document.storage_key).where(Document.user_id == user_id)
        )
        storage_keys = [str(row[0]) for row in docs_res.all()]

        await self.db.delete(user)
        await self.db.commit()

        # Delete object storage files after DB commit so no orphaned records remain.
        try:
            await self.storage.delete_prefix(f"users/{user_id}")
        except Exception as exc:
            logger.warning(
                "account_storage_prefix_delete_failed",
                user_id=str(user_id),
                exc_type=type(exc).__name__,
            )
        for key in storage_keys:
            try:
                await self.storage.delete(key)
            except Exception:
                continue

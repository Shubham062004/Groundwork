from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import BadRequestError, ConflictError, NotFoundError
from app.models.attempt_answer import AttemptAnswer
from app.models.exam import Exam
from app.models.exam_attempt import ExamAttempt
from app.repositories.attempt_repository import AttemptRepository
from app.repositories.exam_repository import ExamRepository
from app.schemas.attempt import (
    AttemptAnswerStateResponse,
    AttemptDetailResponse,
    UpsertAnswerRequest,
)
from app.schemas.exam import ExamQuestionPublicResponse, QuestionOption, QuestionSourceResponse

DEADLINE_GRACE_SECONDS = 10


def compute_remaining_seconds(deadline_at: datetime | None, now: datetime) -> int | None:
    if deadline_at is None:
        return None
    delta = (deadline_at - now).total_seconds()
    return max(0, int(delta))


def score_attempt_deterministic(
    *,
    attempt: ExamAttempt,
    exam: Exam,
    final_status: str,
    finalized_at: datetime,
) -> None:
    """Deterministically score all saved answers against stored Question answer keys."""
    active_questions = [q for q in exam.questions if q.status == "active"]
    answers_by_qid = {ans.question_id: ans for ans in attempt.answers}
    negative_marking = bool(exam.settings_json.get("negative_marking", False))

    total_score = 0.0
    max_score = 0.0

    for q in active_questions:
        max_score += float(q.marks)
        correct_key = str(q.answer_key_json.get("correct_key", ""))
        ans = answers_by_qid.get(q.id)
        if ans is None or not ans.selected_json or not ans.selected_json.get("key"):
            if ans is not None:
                ans.is_correct = False
                ans.marks_awarded = 0.0
            continue

        selected_key = str(ans.selected_json.get("key", ""))
        is_correct = selected_key == correct_key
        if is_correct:
            awarded = float(q.marks)
        else:
            awarded = round(-0.25 * float(q.marks), 4) if negative_marking else 0.0
        ans.is_correct = is_correct
        ans.marks_awarded = awarded
        total_score += awarded

    attempt.status = final_status
    attempt.submitted_at = finalized_at
    attempt.score = round(total_score, 4)
    attempt.max_score = round(max_score, 4)


class AttemptService:
    """Service managing exam attempts, server-authoritative timers, autosave, and expiry."""

    def __init__(self, session: AsyncSession) -> None:
        self.db = session
        self.attempts = AttemptRepository(session)
        self.exams = ExamRepository(session)

    async def _build_attempt_detail(
        self,
        *,
        attempt: ExamAttempt,
        exam: Exam,
        user_id: uuid.UUID,
        now: datetime,
    ) -> AttemptDetailResponse:
        active_questions = [q for q in exam.questions if q.status == "active"]
        topic_ids = [q.topic_id for q in active_questions if q.topic_id is not None]
        topic_names = await self.exams.get_topic_names_map(user_id=user_id, topic_ids=topic_ids)

        public_questions = [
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
                sources=[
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
                ],
            )
            for q in active_questions
        ]

        answer_states = [
            AttemptAnswerStateResponse(
                question_id=ans.question_id,
                selected_key=ans.selected_json.get("key") if ans.selected_json else None,
                flagged=ans.flagged,
                time_spent_ms=ans.time_spent_ms,
                answered_at=ans.answered_at,
            )
            for ans in attempt.answers
        ]

        return AttemptDetailResponse(
            id=attempt.id,
            exam_id=attempt.exam_id,
            exam_title=exam.title,
            exam_mode=exam.mode,
            status=attempt.status,
            started_at=attempt.started_at,
            deadline_at=attempt.deadline_at,
            submitted_at=attempt.submitted_at,
            server_now=now,
            remaining_seconds=(
                compute_remaining_seconds(attempt.deadline_at, now)
                if attempt.status == "in_progress"
                else 0
            ),
            score=attempt.score,
            max_score=attempt.max_score,
            questions=public_questions,
            answers=answer_states,
        )

    async def start_or_resume_attempt(
        self,
        *,
        exam_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> AttemptDetailResponse:
        exam = await self.exams.get_by_id_for_user(
            exam_id=exam_id,
            user_id=user_id,
            include_questions=True,
        )
        if exam is None:
            raise NotFoundError(code="EXAM_NOT_FOUND", message="Exam not found")
        if exam.status != "published":
            raise ConflictError(
                code="EXAM_NOT_PUBLISHED",
                message="Publish the exam before starting an attempt",
            )

        now = datetime.now(UTC)
        existing = await self.attempts.get_in_progress_for_exam_user(
            exam_id=exam_id,
            user_id=user_id,
        )
        if existing is not None:
            if (
                existing.deadline_at is not None
                and now > existing.deadline_at + timedelta(seconds=DEADLINE_GRACE_SECONDS)
            ):
                score_attempt_deterministic(
                    attempt=existing,
                    exam=exam,
                    final_status="expired",
                    finalized_at=existing.deadline_at,
                )
                await self.db.commit()
            else:
                return await self._build_attempt_detail(
                    attempt=existing,
                    exam=exam,
                    user_id=user_id,
                    now=now,
                )

        active_questions = [q for q in exam.questions if q.status == "active"]
        if not active_questions:
            raise BadRequestError(
                code="NO_ACTIVE_QUESTIONS",
                message="This exam has no active questions",
            )

        max_score = round(sum(float(q.marks) for q in active_questions), 4)
        duration_minutes = exam.settings_json.get("duration_minutes")
        deadline_at = (
            now + timedelta(minutes=int(duration_minutes))
            if duration_minutes is not None
            else None
        )

        try:
            attempt = await self.attempts.create_attempt(
                exam_id=exam.id,
                user_id=user_id,
                started_at=now,
                deadline_at=deadline_at,
                max_score=max_score,
            )
            await self.db.commit()
            loaded = await self.attempts.get_by_id_for_user(
                attempt_id=attempt.id,
                user_id=user_id,
            )
            assert loaded is not None
            return await self._build_attempt_detail(
                attempt=loaded,
                exam=exam,
                user_id=user_id,
                now=now,
            )
        except IntegrityError:
            await self.db.rollback()
            resumed = await self.attempts.get_in_progress_for_exam_user(
                exam_id=exam_id,
                user_id=user_id,
            )
            if resumed is None:
                raise
            return await self._build_attempt_detail(
                attempt=resumed,
                exam=exam,
                user_id=user_id,
                now=now,
            )

    async def get_attempt(
        self,
        *,
        attempt_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> AttemptDetailResponse:
        attempt = await self.attempts.get_by_id_for_user(attempt_id=attempt_id, user_id=user_id)
        if attempt is None:
            raise NotFoundError(code="ATTEMPT_NOT_FOUND", message="Exam attempt not found")

        now = datetime.now(UTC)
        if (
            attempt.status == "in_progress"
            and attempt.deadline_at is not None
            and now > attempt.deadline_at + timedelta(seconds=DEADLINE_GRACE_SECONDS)
        ):
            score_attempt_deterministic(
                attempt=attempt,
                exam=attempt.exam,
                final_status="expired",
                finalized_at=attempt.deadline_at,
            )
            await self.db.commit()

        return await self._build_attempt_detail(
            attempt=attempt,
            exam=attempt.exam,
            user_id=user_id,
            now=now,
        )

    async def upsert_answer(
        self,
        *,
        attempt_id: uuid.UUID,
        question_id: uuid.UUID,
        user_id: uuid.UUID,
        payload: UpsertAnswerRequest,
    ) -> AttemptAnswerStateResponse:
        attempt = await self.attempts.get_by_id_for_user(attempt_id=attempt_id, user_id=user_id)
        if attempt is None:
            raise NotFoundError(code="ATTEMPT_NOT_FOUND", message="Exam attempt not found")

        if attempt.status == "submitted":
            raise ConflictError(
                code="ATTEMPT_ALREADY_SUBMITTED",
                message="Answers cannot be changed after the attempt has been submitted",
            )
        if attempt.status == "expired":
            raise ConflictError(
                code="ATTEMPT_EXPIRED",
                message="This exam attempt has expired",
            )

        now = datetime.now(UTC)
        if (
            attempt.deadline_at is not None
            and now > attempt.deadline_at + timedelta(seconds=DEADLINE_GRACE_SECONDS)
        ):
            score_attempt_deterministic(
                attempt=attempt,
                exam=attempt.exam,
                final_status="expired",
                finalized_at=attempt.deadline_at,
            )
            await self.db.commit()
            raise ConflictError(
                code="ATTEMPT_EXPIRED",
                message="Exam time limit and grace period have expired; attempt finalized",
            )

        target_q = next(
            (q for q in attempt.exam.questions if q.id == question_id and q.status == "active"),
            None,
        )
        if target_q is None:
            raise NotFoundError(code="QUESTION_NOT_FOUND", message="Question not found in exam")

        if payload.selected_key is not None:
            valid_keys = {str(opt.get("key", "")) for opt in target_q.options_json}
            if payload.selected_key not in valid_keys:
                raise BadRequestError(
                    code="INVALID_OPTION_KEY",
                    message=f"Invalid option key {payload.selected_key!r}",
                )

        saved: AttemptAnswer = await self.attempts.upsert_answer(
            attempt_id=attempt.id,
            question_id=question_id,
            selected_key=payload.selected_key,
            flagged=payload.flagged,
            time_spent_ms=payload.time_spent_ms,
            now=now,
        )
        await self.db.commit()
        return AttemptAnswerStateResponse(
            question_id=saved.question_id,
            selected_key=saved.selected_json.get("key") if saved.selected_json else None,
            flagged=saved.flagged,
            time_spent_ms=saved.time_spent_ms,
            answered_at=saved.answered_at,
        )

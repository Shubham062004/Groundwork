from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.exam import ExamQuestionPublicResponse, QuestionOption, QuestionSourceResponse


class UpsertAnswerRequest(BaseModel):
    selected_key: Literal["A", "B", "C", "D"] | None = None
    flagged: bool = False
    time_spent_ms: int = Field(default=0, ge=0, le=86_400_000)


class AttemptAnswerStateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    question_id: uuid.UUID
    selected_key: str | None = None
    flagged: bool
    time_spent_ms: int
    answered_at: datetime | None = None


class AttemptDetailResponse(BaseModel):
    id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    exam_mode: str
    status: str
    started_at: datetime
    deadline_at: datetime | None
    submitted_at: datetime | None
    server_now: datetime
    remaining_seconds: int | None
    score: float | None
    max_score: float
    questions: list[ExamQuestionPublicResponse]
    answers: list[AttemptAnswerStateResponse]


class AttemptSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    exam_id: uuid.UUID
    status: str
    started_at: datetime
    deadline_at: datetime | None
    submitted_at: datetime | None
    score: float | None
    max_score: float


class AttemptQuestionResultResponse(BaseModel):
    id: uuid.UUID
    position: int
    prompt: str
    options: list[QuestionOption]
    difficulty: str
    topic_id: uuid.UUID | None
    topic_name: str | None
    marks: float
    selected_key: str | None
    correct_key: str
    is_correct: bool
    marks_awarded: float
    flagged: bool
    time_spent_ms: int
    explanation: str
    sources: list[QuestionSourceResponse]


class TopicBreakdownItem(BaseModel):
    topic_id: uuid.UUID | None
    topic_name: str
    total_questions: int
    correct_count: int
    accuracy: float
    score: float
    max_score: float


class PreviousAttemptComparison(BaseModel):
    previous_attempt_id: uuid.UUID
    previous_score: float
    previous_max_score: float
    previous_percentage: float
    percentage_delta: float
    submitted_at: datetime


class AttemptResultResponse(BaseModel):
    id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    exam_mode: str
    status: str
    started_at: datetime
    submitted_at: datetime
    time_taken_seconds: int
    score: float
    max_score: float
    percentage: float
    correct_count: int
    incorrect_count: int
    unanswered_count: int
    total_questions: int
    scoring_note: str
    questions: list[AttemptQuestionResultResponse]
    topic_breakdown: list[TopicBreakdownItem]
    previous_attempt: PreviousAttemptComparison | None = None

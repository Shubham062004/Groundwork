from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.schemas.exam import QuestionSourceResponse


class NextStepAction(BaseModel):
    kind: str  # resume_attempt | practice_recommendation | take_first_exam | upload_document
    title: str
    description: str
    cta_label: str
    href: str
    recommendation_id: uuid.UUID | None = None


class AttemptTrendPoint(BaseModel):
    attempt_id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    percentage: float
    score: float
    max_score: float
    submitted_at: datetime


class RecentDocumentItem(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    page_count: int
    created_at: datetime


class RecentExamItem(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    mode: str
    question_count: int
    created_at: datetime


class RecentChatItem(BaseModel):
    id: uuid.UUID
    title: str
    updated_at: datetime


class ProgressOverviewResponse(BaseModel):
    total_documents: int
    ready_documents: int
    total_exams: int
    completed_attempts: int
    average_percentage: float | None
    topics_strong: int
    topics_developing: int
    topics_needs_revision: int
    topics_not_enough_data: int
    next_step: NextStepAction
    in_progress_attempt_id: uuid.UUID | None = None
    in_progress_exam_title: str | None = None
    score_trend: list[AttemptTrendPoint]
    recent_documents: list[RecentDocumentItem]
    recent_exams: list[RecentExamItem]
    recent_chats: list[RecentChatItem]


class TopicMasteryItemResponse(BaseModel):
    topic_id: uuid.UUID
    topic_name: str
    document_id: uuid.UUID
    document_title: str
    alpha: float
    beta: float
    n_questions: int
    n_attempts: int
    accuracy: float | None
    mastery: float
    label: str
    trend_direction: str
    trend_delta: float
    last_practiced_at: datetime | None


class TopicMistakeResponse(BaseModel):
    attempt_id: uuid.UUID
    exam_id: uuid.UUID
    exam_title: str
    question_id: uuid.UUID
    prompt: str
    selected_key: str | None
    correct_key: str
    explanation: str
    submitted_at: datetime
    sources: list[QuestionSourceResponse]


class TopicPassagePreview(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_start: int
    page_end: int
    excerpt: str
    extraction_method: str


class TopicMasteryDetailResponse(TopicMasteryItemResponse):
    recent_mistakes: list[TopicMistakeResponse]
    source_passages: list[TopicPassagePreview]

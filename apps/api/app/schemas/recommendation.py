from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.progress import TopicPassagePreview


class RecommendationResponse(BaseModel):
    id: uuid.UUID
    topic_id: uuid.UUID
    topic_name: str
    document_id: uuid.UUID
    document_title: str
    kind: str
    status: str
    priority_score: float
    mastery: float
    n_questions: int
    n_attempts: int
    mastery_before: float | None = None
    mastery_after: float | None = None
    practice_exam_id: uuid.UUID | None = None
    reason_json: dict[str, Any]
    review_passages: list[TopicPassagePreview] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class RecommendationPracticeRequest(BaseModel):
    question_count: int = Field(default=8, ge=5, le=10)
    duration_minutes: int | None = Field(default=15, ge=1, le=120)

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class DifficultyMix(BaseModel):
    easy: int = Field(default=30, ge=0, le=100)
    medium: int = Field(default=50, ge=0, le=100)
    hard: int = Field(default=20, ge=0, le=100)

    @model_validator(mode="after")
    def _check_positive_sum(self) -> DifficultyMix:
        if self.easy + self.medium + self.hard <= 0:
            raise ValueError("Difficulty mix weights must sum to more than 0")
        return self


class CreateExamRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    document_ids: list[uuid.UUID] = Field(min_length=1)
    topic_ids: list[uuid.UUID] = Field(default_factory=list)
    question_count: int = Field(default=10, ge=5, le=50)
    difficulty_mix: DifficultyMix = Field(default_factory=DifficultyMix)
    duration_minutes: int | None = Field(default=None, ge=1, le=240)
    marks_per_question: float = Field(default=1.0, gt=0, le=100)
    negative_marking: bool = False
    mode: Literal["standard", "practice"] = "standard"


class QuestionOption(BaseModel):
    key: str
    text: str


class QuestionSourceResponse(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID | None
    chunk_id: uuid.UUID | None
    document_title: str
    document_available: bool
    page_start: int
    page_end: int
    supporting_quote: str


class ExamQuestionPublicResponse(BaseModel):
    """Question representation without answer_key_json or explanation prior to submission."""

    id: uuid.UUID
    exam_id: uuid.UUID
    position: int
    type: str
    prompt: str
    options: list[QuestionOption]
    difficulty: str
    topic_id: uuid.UUID | None
    topic_name: str | None = None
    marks: float
    status: str
    verifier_passed: bool
    sources: list[QuestionSourceResponse] = Field(default_factory=list)


class ExamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    mode: str
    settings_json: dict[str, Any]
    status: str
    generation_report_json: dict[str, Any] | None = None
    version: int
    published_at: datetime | None = None
    question_count: int = 0
    created_at: datetime
    updated_at: datetime


class ExamDetailResponse(ExamResponse):
    questions: list[ExamQuestionPublicResponse] = Field(default_factory=list)


class ExamStatusResponse(BaseModel):
    id: uuid.UUID
    status: str
    version: int
    generation_report_json: dict[str, Any] | None = None
    question_count: int = 0


class ExamListResponse(BaseModel):
    items: list[ExamResponse]
    next_cursor: str | None = None
    has_more: bool = False

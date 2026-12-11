from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    kind: str
    status: str
    stage: str
    progress: int
    attempts: int
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    metrics_json: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    original_filename: str
    size_bytes: int
    page_count: int
    status: str
    error_code: str | None
    error_message: str | None
    ocr_page_count: int
    ocr_warning: str | None
    created_at: datetime
    updated_at: datetime
    latest_job: ProcessingJobResponse | None = None


class DocumentDetailResponse(DocumentResponse):
    chunk_count: int = 0
    topic_count: int = 0
    jobs: list[ProcessingJobResponse] = Field(default_factory=list)


class DocumentStatusResponse(BaseModel):
    id: uuid.UUID
    status: str
    page_count: int
    ocr_page_count: int
    ocr_warning: str | None
    error_code: str | None
    error_message: str | None
    latest_job: ProcessingJobResponse | None = None


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    next_cursor: str | None = None
    has_more: bool = False


class DocumentRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class DocumentPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    document_id: uuid.UUID
    page_number: int
    text: str
    extraction_method: str
    ocr_confidence: float | None
    char_count: int

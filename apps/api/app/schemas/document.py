from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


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

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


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

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class TopicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    parent_id: uuid.UUID | None
    name: str
    slug: str
    order_index: int
    source: str
    chunk_count: int = 0
    created_at: datetime
    updated_at: datetime


class TopicRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class TopicMergeRequest(BaseModel):
    target_topic_id: uuid.UUID
    source_topic_ids: list[uuid.UUID] = Field(min_length=1)

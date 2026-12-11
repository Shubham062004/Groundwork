from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ChatCitation(BaseModel):
    source_label: str
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    page_start: int
    page_end: int
    excerpt: str
    extraction_method: str


class CreateChatSessionRequest(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    document_ids: list[uuid.UUID] = Field(default_factory=list)


class UpdateChatSessionRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    document_ids: list[uuid.UUID] | None = None


class SendChatMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    document_ids: list[uuid.UUID] | None = None


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID
    role: str
    content: str
    status: str
    model: str | None
    citations_json: list[dict[str, Any]] | None = None
    retrieval_json: dict[str, Any] | None = None
    prompt_version: str | None = None
    created_at: datetime


class ChatSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    document_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime


class ChatSessionListResponse(BaseModel):
    items: list[ChatSessionResponse]
    next_cursor: str | None = None
    has_more: bool = False


class ChatSessionDetailResponse(ChatSessionResponse):
    messages: list[ChatMessageResponse] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)

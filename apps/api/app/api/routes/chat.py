from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import get_current_user, get_db, require_csrf
from app.core.rate_limit import CHAT_RATE_LIMIT, rate_limit_by_user
from app.models.user import User
from app.schemas.chat import (
    ChatSessionDetailResponse,
    ChatSessionListResponse,
    ChatSessionResponse,
    CreateChatSessionRequest,
    SendChatMessageRequest,
    UpdateChatSessionRequest,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "/sessions",
    response_model=ChatSessionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
async def create_chat_session(
    payload: CreateChatSessionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatSessionDetailResponse:
    """Create a new Learn-mode chat session scoped to selected ready documents."""
    service = ChatService(db, settings)
    return await service.create_session(
        user_id=user.id,
        title=payload.title,
        document_ids=payload.document_ids,
    )


@router.get("/sessions", response_model=ChatSessionListResponse)
async def list_chat_sessions(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatSessionListResponse:
    """List chat sessions owned by the current user with cursor pagination."""
    service = ChatService(db, settings)
    return await service.list_sessions(user_id=user.id, cursor=cursor, limit=limit)


@router.get("/sessions/{session_id}", response_model=ChatSessionDetailResponse)
async def get_chat_session(
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatSessionDetailResponse:
    """Retrieve a chat session, its message history, and suggested starter questions."""
    service = ChatService(db, settings)
    return await service.get_session_detail(session_id=session_id, user_id=user.id)


@router.patch(
    "/sessions/{session_id}",
    response_model=ChatSessionResponse,
    dependencies=[Depends(require_csrf)],
)
async def update_chat_session(
    session_id: uuid.UUID,
    payload: UpdateChatSessionRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ChatSessionResponse:
    """Rename a chat session or change its active document scope."""
    service = ChatService(db, settings)
    return await service.update_session(
        session_id=session_id,
        user_id=user.id,
        title=payload.title,
        document_ids=payload.document_ids,
    )


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_chat_session(
    session_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Delete a chat session owned by the current user."""
    service = ChatService(db, settings)
    await service.delete_session(session_id=session_id, user_id=user.id)


@router.post(
    "/sessions/{session_id}/messages",
    dependencies=[
        Depends(require_csrf),
        Depends(rate_limit_by_user(CHAT_RATE_LIMIT)),
    ],
)
async def send_chat_message(
    session_id: uuid.UUID,
    payload: SendChatMessageRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Send a question and stream a source-grounded answer over Server-Sent Events."""
    service = ChatService(db, settings)
    _chat, scoped_ids, cleaned_question = await service.prepare_message_turn(
        session_id=session_id,
        user_id=user.id,
        content=payload.content,
        document_ids=payload.document_ids,
    )
    stream = service.stream_grounded_reply(
        session_id=session_id,
        user_id=user.id,
        question=cleaned_question,
        document_ids=scoped_ids,
    )
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

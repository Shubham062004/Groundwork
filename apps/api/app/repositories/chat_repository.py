from __future__ import annotations

import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat_message import ChatMessage
from app.models.chat_session import ChatSession
from app.repositories.base import BaseRepository, decode_cursor, encode_cursor


class ChatRepository(BaseRepository[ChatSession]):
    """Data access layer for ChatSessions and ChatMessages, strictly scoped by user_id."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create_session(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        document_ids: list[uuid.UUID],
    ) -> ChatSession:
        chat = ChatSession(
            user_id=user_id,
            title=title[:255],
            document_ids=document_ids,
        )
        self.session.add(chat)
        await self.session.flush()
        return chat

    async def get_session_for_user(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ChatSession | None:
        result = await self.session.execute(
            select(ChatSession).where(
                ChatSession.id == session_id,
                ChatSession.user_id == user_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_sessions_for_user(
        self,
        *,
        user_id: uuid.UUID,
        cursor: str | None = None,
        limit: int = 20,
    ) -> tuple[list[ChatSession], str | None, bool]:
        stmt = select(ChatSession).where(ChatSession.user_id == user_id)
        if cursor:
            cursor_ts, cursor_id = decode_cursor(cursor)
            stmt = stmt.where(
                or_(
                    ChatSession.updated_at < cursor_ts,
                    and_(ChatSession.updated_at == cursor_ts, ChatSession.id < cursor_id),
                )
            )
        stmt = stmt.order_by(ChatSession.updated_at.desc(), ChatSession.id.desc()).limit(limit + 1)
        result = await self.session.execute(stmt)
        rows = list(result.scalars().all())
        has_more = len(rows) > limit
        items = rows[:limit]
        next_cursor = (
            encode_cursor(items[-1].updated_at, items[-1].id) if has_more and items else None
        )
        return items, next_cursor, has_more

    async def list_messages(self, *, session_id: uuid.UUID) -> list[ChatMessage]:
        result = await self.session.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
        )
        return list(result.scalars().all())

    async def list_recent_messages(
        self,
        *,
        session_id: uuid.UUID,
        limit: int = 6,
    ) -> list[ChatMessage]:
        result = await self.session.execute(
            select(ChatMessage)
            .where(ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        )
        rows = list(result.scalars().all())
        rows.reverse()
        return rows

    async def create_message(
        self,
        *,
        session_id: uuid.UUID,
        role: str,
        content: str,
        status: str = "completed",
        model: str | None = None,
        citations_json: list[dict[str, object]] | None = None,
        retrieval_json: dict[str, object] | None = None,
        prompt_version: str | None = None,
    ) -> ChatMessage:
        msg = ChatMessage(
            session_id=session_id,
            role=role,
            content=content,
            status=status,
            model=model,
            citations_json=citations_json,
            retrieval_json=retrieval_json,
            prompt_version=prompt_version,
        )
        self.session.add(msg)
        await self.session.flush()
        return msg

    async def delete_session(self, chat: ChatSession) -> None:
        await self.session.delete(chat)
        await self.session.flush()

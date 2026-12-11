from __future__ import annotations

import html
import json
import re
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import BadRequestError, NotFoundError, RateLimitError
from app.core.logging import get_logger
from app.db.session import session_scope
from app.llm import LLMGateway, LLMMessage, LLMProviderError, has_llm_credentials
from app.models.chat_session import ChatSession
from app.models.document import Document
from app.models.topic import Topic
from app.rag.prompts.chat import (
    CHAT_ANSWER_V1_SYSTEM,
    CHAT_ANSWER_V1_VERSION,
    QUERY_REWRITE_V1_SYSTEM,
    QUERY_REWRITE_V1_VERSION,
)
from app.rag.retrieval import RetrievedChunk, retrieve_evidence
from app.repositories.chat_repository import ChatRepository
from app.schemas.chat import (
    ChatCitation,
    ChatMessageResponse,
    ChatSessionDetailResponse,
    ChatSessionListResponse,
    ChatSessionResponse,
)

logger = get_logger(__name__)

_CITATION_TAG_RE = re.compile(r"\[S(\d+)\]")


def _sse_event(event: str, payload: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, default=str)}\n\n"


def _format_source_block(chunk: RetrievedChunk) -> str:
    pages = (
        f"{chunk.page_start}"
        if chunk.page_start == chunk.page_end
        else f"{chunk.page_start}-{chunk.page_end}"
    )
    safe_title = html.escape(chunk.document_title, quote=True)
    safe_text = html.escape(chunk.text, quote=False)
    return f'<source id="{chunk.source_label}" doc="{safe_title}" pages="{pages}">\n{safe_text}\n</source>'


def _make_excerpt(text: str, max_chars: int = 300) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 1].rstrip() + "…"


def extract_validated_citations(
    answer_text: str,
    retrieved_chunks: list[RetrievedChunk],
) -> list[dict[str, Any]]:
    """Parse [S#] references from answer text and resolve only against provided chunks."""
    by_label = {chunk.source_label: chunk for chunk in retrieved_chunks}
    ordered_labels: list[str] = []
    seen: set[str] = set()
    for num in _CITATION_TAG_RE.findall(answer_text):
        label = f"S{num}"
        if label in by_label and label not in seen:
            seen.add(label)
            ordered_labels.append(label)

    citations: list[dict[str, Any]] = []
    for label in ordered_labels:
        chunk = by_label[label]
        citation = ChatCitation(
            source_label=chunk.source_label,
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            document_title=chunk.document_title,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            excerpt=_make_excerpt(chunk.text, 300),
            extraction_method=chunk.extraction_method,
        )
        citations.append(citation.model_dump(mode="json"))
    return citations


class ChatService:
    """Service managing Learn-mode study chat sessions and grounded SSE answers."""

    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.db = session
        self.settings = settings
        self.chats = ChatRepository(session)

    async def _validate_owned_document_ids(
        self,
        *,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
    ) -> list[uuid.UUID]:
        unique_ids = list(dict.fromkeys(document_ids))
        if not unique_ids:
            return []
        result = await self.db.execute(
            select(Document.id).where(
                Document.user_id == user_id,
                Document.id.in_(unique_ids),
                Document.deleted_at.is_(None),
            )
        )
        found = {row[0] for row in result.all()}
        if len(found) != len(unique_ids):
            raise NotFoundError(
                code="DOCUMENT_NOT_FOUND",
                message="One or more selected documents were not found",
            )
        return unique_ids

    async def _get_default_ready_document_ids(self, *, user_id: uuid.UUID) -> list[uuid.UUID]:
        result = await self.db.execute(
            select(Document.id)
            .where(
                Document.user_id == user_id,
                Document.status == "ready",
                Document.deleted_at.is_(None),
            )
            .order_by(Document.created_at.desc())
            .limit(10)
        )
        return [row[0] for row in result.all()]

    async def _suggested_questions_for_documents(
        self,
        *,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
    ) -> list[str]:
        if not document_ids:
            return []
        result = await self.db.execute(
            select(Topic.name)
            .join(Document, Topic.document_id == Document.id)
            .where(
                Topic.user_id == user_id,
                Topic.document_id.in_(document_ids),
                Document.user_id == user_id,
                Document.status == "ready",
                Document.deleted_at.is_(None),
            )
            .order_by(Topic.order_index.asc())
            .limit(4)
        )
        topic_names = [str(row[0]) for row in result.all()]
        return [
            f"Explain the core ideas of {name} with an example from my notes."
            for name in topic_names
        ]

    async def create_session(
        self,
        *,
        user_id: uuid.UUID,
        title: str | None,
        document_ids: list[uuid.UUID],
    ) -> ChatSessionDetailResponse:
        if document_ids:
            validated_ids = await self._validate_owned_document_ids(
                user_id=user_id,
                document_ids=document_ids,
            )
        else:
            validated_ids = await self._get_default_ready_document_ids(user_id=user_id)

        cleaned_title = (title or "").strip()[:255] or "New Study Chat"
        chat = await self.chats.create_session(
            user_id=user_id,
            title=cleaned_title,
            document_ids=validated_ids,
        )
        suggested = await self._suggested_questions_for_documents(
            user_id=user_id,
            document_ids=validated_ids,
        )
        await self.db.commit()
        await self.db.refresh(chat)
        dto = ChatSessionDetailResponse.model_validate(chat)
        dto.messages = []
        dto.suggested_questions = suggested
        return dto

    async def list_sessions(
        self,
        *,
        user_id: uuid.UUID,
        cursor: str | None = None,
        limit: int = 20,
    ) -> ChatSessionListResponse:
        sessions, next_cursor, has_more = await self.chats.list_sessions_for_user(
            user_id=user_id,
            cursor=cursor,
            limit=limit,
        )
        return ChatSessionListResponse(
            items=[ChatSessionResponse.model_validate(s) for s in sessions],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_session_detail(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ChatSessionDetailResponse:
        chat = await self.chats.get_session_for_user(session_id=session_id, user_id=user_id)
        if chat is None:
            raise NotFoundError(code="CHAT_SESSION_NOT_FOUND", message="Chat session not found")
        messages = await self.chats.list_messages(session_id=chat.id)
        suggested = await self._suggested_questions_for_documents(
            user_id=user_id,
            document_ids=list(chat.document_ids),
        )
        detail = ChatSessionDetailResponse.model_validate(chat)
        detail.messages = [ChatMessageResponse.model_validate(m) for m in messages]
        detail.suggested_questions = suggested
        return detail

    async def update_session(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str | None,
        document_ids: list[uuid.UUID] | None,
    ) -> ChatSessionResponse:
        chat = await self.chats.get_session_for_user(session_id=session_id, user_id=user_id)
        if chat is None:
            raise NotFoundError(code="CHAT_SESSION_NOT_FOUND", message="Chat session not found")

        if title is not None:
            cleaned = " ".join(title.strip().split())
            if not cleaned:
                raise BadRequestError(code="INVALID_TITLE", message="Title cannot be blank")
            chat.title = cleaned[:255]

        if document_ids is not None:
            chat.document_ids = await self._validate_owned_document_ids(
                user_id=user_id,
                document_ids=document_ids,
            )

        await self.db.commit()
        await self.db.refresh(chat)
        return ChatSessionResponse.model_validate(chat)

    async def delete_session(self, *, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
        chat = await self.chats.get_session_for_user(session_id=session_id, user_id=user_id)
        if chat is None:
            raise NotFoundError(code="CHAT_SESSION_NOT_FOUND", message="Chat session not found")
        await self.chats.delete_session(chat)
        await self.db.commit()

    async def prepare_message_turn(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        content: str,
        document_ids: list[uuid.UUID] | None,
    ) -> tuple[ChatSession, list[uuid.UUID], str]:
        """Validate session, optional document scope override, and question text before SSE starts."""
        chat = await self.chats.get_session_for_user(session_id=session_id, user_id=user_id)
        if chat is None:
            raise NotFoundError(code="CHAT_SESSION_NOT_FOUND", message="Chat session not found")

        cleaned_content = content.strip()
        if not cleaned_content:
            raise BadRequestError(code="EMPTY_MESSAGE", message="Message cannot be empty")

        if document_ids is not None:
            scoped_ids = await self._validate_owned_document_ids(
                user_id=user_id,
                document_ids=document_ids,
            )
            chat.document_ids = scoped_ids
            await self.db.commit()
        else:
            scoped_ids = list(chat.document_ids)

        await LLMGateway(settings=self.settings).ensure_within_budget(
            user_id=user_id,
            purpose="chat_preflight",
            record_violation=True,
        )
        return chat, scoped_ids, cleaned_content

    async def stream_grounded_reply(
        self,
        *,
        session_id: uuid.UUID,
        user_id: uuid.UUID,
        question: str,
        document_ids: list[uuid.UUID],
    ) -> AsyncIterator[str]:
        """Execute query rewrite, hybrid retrieval, and SSE-streamed grounded answer."""
        history_messages: list[LLMMessage] = []
        user_message_id: uuid.UUID

        async with session_scope() as tx:
            repo = ChatRepository(tx)
            chat = await repo.get_session_for_user(session_id=session_id, user_id=user_id)
            if chat is None:
                yield _sse_event(
                    "error",
                    {"code": "CHAT_SESSION_NOT_FOUND", "message": "Chat session not found"},
                )
                return

            prior = await repo.list_recent_messages(session_id=session_id, limit=6)
            for msg in prior:
                if msg.role in {"user", "assistant"} and msg.content.strip():
                    history_messages.append(
                        LLMMessage(
                            role="user" if msg.role == "user" else "assistant",
                            content=msg.content[:1200],
                        )
                    )

            user_msg = await repo.create_message(
                session_id=session_id,
                role="user",
                content=question,
                status="completed",
            )
            user_message_id = user_msg.id
            if chat.title == "New Study Chat":
                chat.title = " ".join(question.split())[:72] or "Study Chat"
            chat.updated_at = datetime.now(UTC)

        gateway = LLMGateway(settings=self.settings)

        # Rewrite follow-up question into standalone query when history exists.
        search_query = question
        if history_messages and has_llm_credentials(self.settings):
            try:
                history_text = "\n".join(
                    f"{m.role.upper()}: {m.content}" for m in history_messages[-6:]
                )
                rewrite_prompt = (
                    f"Recent conversation:\n{history_text}\n\n"
                    f"Latest student question:\n{question}"
                )
                rewrite_res = await gateway.complete_text(
                    user_id=user_id,
                    purpose="query_rewrite",
                    prompt_version=QUERY_REWRITE_V1_VERSION,
                    tier="fast",
                    system=QUERY_REWRITE_V1_SYSTEM,
                    messages=[LLMMessage(role="user", content=rewrite_prompt)],
                    temperature=0.0,
                    max_tokens=160,
                )
                candidate_query = rewrite_res.text.strip().strip('"').strip("'")
                if candidate_query:
                    search_query = candidate_query
            except RateLimitError as exc:
                yield _sse_event("error", {"code": exc.code, "message": exc.message})
                return
            except Exception as exc:
                logger.warning("query_rewrite_failed_fallback", exc_type=type(exc).__name__)

        async with session_scope() as tx:
            retrieval = await retrieve_evidence(
                session=tx,
                settings=self.settings,
                user_id=user_id,
                document_ids=document_ids,
                query=search_query,
            )

        retrieval_meta: dict[str, Any] = {
            **retrieval.diagnostics,
            "rewritten_query": search_query if search_query != question else None,
        }

        yield _sse_event(
            "meta",
            {
                "user_message_id": str(user_message_id),
                "rewritten_query": retrieval_meta["rewritten_query"],
                "sufficient_evidence": retrieval.sufficient_evidence,
                "diagnostics": retrieval_meta,
                "sources": [
                    {
                        "source_label": c.source_label,
                        "document_id": str(c.document_id),
                        "document_title": c.document_title,
                        "page_start": c.page_start,
                        "page_end": c.page_end,
                    }
                    for c in retrieval.chunks
                ],
            },
        )

        # Honest insufficient-evidence response without invoking the answer LLM.
        if not retrieval.sufficient_evidence:
            if retrieval.reason == "no_ready_documents":
                fallback_text = (
                    "No ready documents are selected for this chat yet. "
                    "Select at least one processed PDF or upload your study notes to ask grounded questions."
                )
            else:
                fallback_text = (
                    "I could not find enough matching evidence in your selected documents to answer "
                    "this reliably. Try rephrasing with exact terms from your notes, expanding the "
                    "selected document scope, or uploading the section that covers this topic."
                )

            yield _sse_event("token", {"delta": fallback_text})
            yield _sse_event("citations", {"citations": []})

            async with session_scope() as tx:
                repo = ChatRepository(tx)
                assistant_msg = await repo.create_message(
                    session_id=session_id,
                    role="assistant",
                    content=fallback_text,
                    status="insufficient_evidence",
                    model=None,
                    citations_json=[],
                    retrieval_json=retrieval_meta,
                    prompt_version=CHAT_ANSWER_V1_VERSION,
                )
                await tx.flush()
                done_payload = ChatMessageResponse.model_validate(assistant_msg).model_dump(
                    mode="json"
                )

            yield _sse_event("done", {"message": done_payload})
            return

        if not has_llm_credentials(self.settings):
            err_msg = (
                "No LLM provider credentials are configured. Set ANTHROPIC_API_KEY, "
                "OPENAI_API_KEY, or configure Ollama to generate grounded answers."
            )
            yield _sse_event("error", {"code": "LLM_NOT_CONFIGURED", "message": err_msg})
            async with session_scope() as tx:
                repo = ChatRepository(tx)
                await repo.create_message(
                    session_id=session_id,
                    role="assistant",
                    content=err_msg,
                    status="error",
                    citations_json=[],
                    retrieval_json=retrieval_meta,
                    prompt_version=CHAT_ANSWER_V1_VERSION,
                )
            return

        sources_xml = "\n\n".join(_format_source_block(chunk) for chunk in retrieval.chunks)
        grounded_user_prompt = (
            f"Study sources:\n{sources_xml}\n\n"
            f"Student question:\n{question}\n\n"
            "Remember: answer only from the sources above and cite every factual sentence with [S#]."
        )
        llm_messages = [*history_messages[-4:], LLMMessage(role="user", content=grounded_user_prompt)]
        model_used = gateway.resolve_model("quality")

        chunks_text: list[str] = []
        try:
            async for stream_chunk in gateway.stream_text(
                user_id=user_id,
                purpose="chat_answer",
                prompt_version=CHAT_ANSWER_V1_VERSION,
                tier="quality",
                system=CHAT_ANSWER_V1_SYSTEM,
                messages=llm_messages,
                temperature=0.2,
                max_tokens=2048,
            ):
                if stream_chunk.delta:
                    chunks_text.append(stream_chunk.delta)
                    yield _sse_event("token", {"delta": stream_chunk.delta})
        except (LLMProviderError, RateLimitError) as exc:
            logger.warning("chat_stream_llm_error", session_id=str(session_id), error=str(exc))
            err_code = exc.code if isinstance(exc, RateLimitError) else "LLM_UNAVAILABLE"
            err_message = exc.message if isinstance(exc, RateLimitError) else str(exc)
            yield _sse_event("error", {"code": err_code, "message": err_message})
            async with session_scope() as tx:
                repo = ChatRepository(tx)
                await repo.create_message(
                    session_id=session_id,
                    role="assistant",
                    content="".join(chunks_text) or f"Generation failed: {err_message}",
                    status="error",
                    model=model_used,
                    citations_json=[],
                    retrieval_json=retrieval_meta,
                    prompt_version=CHAT_ANSWER_V1_VERSION,
                )
            return

        full_text = "".join(chunks_text).strip()
        citations = extract_validated_citations(full_text, retrieval.chunks)
        yield _sse_event("citations", {"citations": citations})

        async with session_scope() as tx:
            repo = ChatRepository(tx)
            assistant_msg = await repo.create_message(
                session_id=session_id,
                role="assistant",
                content=full_text,
                status="completed",
                model=model_used,
                citations_json=citations,
                retrieval_json=retrieval_meta,
                prompt_version=CHAT_ANSWER_V1_VERSION,
            )
            chat = await repo.get_session_for_user(session_id=session_id, user_id=user_id)
            if chat is not None:
                chat.updated_at = datetime.now(UTC)
            await tx.flush()
            done_payload = ChatMessageResponse.model_validate(assistant_msg).model_dump(mode="json")

        yield _sse_event("done", {"message": done_payload})

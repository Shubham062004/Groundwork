from __future__ import annotations

import re
import uuid
from dataclasses import dataclass

import numpy as np
from pydantic import BaseModel, Field

from app.core.config import Settings
from app.core.ids import uuid7
from app.core.logging import get_logger
from app.llm import LLMGateway, has_llm_credentials
from app.rag.chunking import TextChunk
from app.rag.embeddings import Embedder, embed_texts_async
from app.rag.normalize import NormalizedPage
from app.rag.prompts.topics import TOPIC_OUTLINE_V1_SYSTEM, TOPIC_OUTLINE_V1_VERSION

logger = get_logger(__name__)

_SLUG_RE = re.compile(r"[^a-z0-9]+")


class TopicOutlineItem(BaseModel):
    name: str = Field(min_length=2, max_length=140)
    description: str = Field(default="", max_length=320)


class TopicOutlineResponse(BaseModel):
    topics: list[TopicOutlineItem] = Field(min_length=1, max_length=25)


@dataclass(frozen=True)
class ExtractedTopic:
    id: uuid.UUID
    name: str
    slug: str
    description: str
    order_index: int


def slugify_topic_name(name: str) -> str:
    """Create a normalized URL-safe slug from a topic name."""
    cleaned = _SLUG_RE.sub("-", name.strip().lower()).strip("-")
    return (cleaned or "topic")[:160]


def _dedupe_slugs(items: list[TopicOutlineItem]) -> list[ExtractedTopic]:
    seen_slugs: set[str] = set()
    topics: list[ExtractedTopic] = []
    for item in items[:20]:
        clean_name = " ".join(item.name.strip().split())[:160]
        if not clean_name:
            continue
        base_slug = slugify_topic_name(clean_name)
        slug = base_slug
        suffix = 2
        while slug in seen_slugs:
            slug = f"{base_slug[:150]}-{suffix}"
            suffix += 1
        seen_slugs.add(slug)
        topics.append(
            ExtractedTopic(
                id=uuid7(),
                name=clean_name,
                slug=slug,
                description=item.description.strip()[:300],
                order_index=len(topics),
            )
        )
    return topics


def _extract_candidate_headings(pages: list[NormalizedPage]) -> list[str]:
    headings: list[str] = []
    seen: set[str] = set()
    for page in pages:
        for block in re.split(r"\n{2,}", page.text):
            lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
            if len(lines) != 1:
                continue
            line = lines[0]
            if len(line) > 100 or len(line) < 3 or line.endswith("."):
                continue
            is_numbered = bool(re.match(r"^(?:chapter|section|unit|\d+(?:\.\d+)*)\b", line, re.I))
            alpha = [c for c in line if c.isalpha()]
            is_caps = len(alpha) >= 4 and (sum(c.isupper() for c in alpha) / len(alpha)) >= 0.8
            if line.startswith("#") or is_numbered or is_caps:
                cleaned = line.lstrip("#").strip()
                key = cleaned.lower()
                if cleaned and key not in seen:
                    seen.add(key)
                    headings.append(cleaned)
            if len(headings) >= 40:
                return headings
    return headings


def _sample_chunks(chunks: list[TextChunk], max_samples: int = 12) -> list[TextChunk]:
    if len(chunks) <= max_samples:
        return chunks
    indices = np.linspace(0, len(chunks) - 1, num=max_samples, dtype=int).tolist()
    seen: set[int] = set()
    sampled: list[TextChunk] = []
    for idx in indices:
        if idx not in seen:
            seen.add(idx)
            sampled.append(chunks[idx])
    return sampled


def _fallback_topics_from_document(
    document_title: str,
    headings: list[str],
    chunks: list[TextChunk],
) -> list[TopicOutlineItem]:
    items: list[TopicOutlineItem] = []
    for heading in headings[:12]:
        items.append(TopicOutlineItem(name=heading[:120], description=heading[:240]))
    if len(items) < 5 and chunks:
        step = max(1, len(chunks) // 5)
        for idx in range(0, len(chunks), step):
            if len(items) >= 8:
                break
            first_line = chunks[idx].text.splitlines()[0].strip()
            snippet = " ".join(first_line.split()[:6]) or f"{document_title} Part {len(items) + 1}"
            items.append(
                TopicOutlineItem(
                    name=snippet[:120],
                    description=chunks[idx].text[:240],
                )
            )
    if not items:
        items.append(TopicOutlineItem(name=document_title[:120], description=document_title[:240]))
    return items


async def extract_topics_and_assign_chunks(
    *,
    settings: Settings,
    embedder: Embedder,
    user_id: uuid.UUID,
    document_title: str,
    pages: list[NormalizedPage],
    chunks: list[TextChunk],
    chunk_embeddings: list[list[float]],
) -> tuple[list[ExtractedTopic], list[uuid.UUID | None]]:
    """Generate 5-20 document topics using LLM_MODEL_FAST and assign each chunk to its best match."""
    if not chunks:
        return [], []

    headings = _extract_candidate_headings(pages)
    sampled = _sample_chunks(chunks, max_samples=12)

    heading_section = "\n".join(f"- {h}" for h in headings) if headings else "(none detected)"
    sample_section = "\n\n".join(
        f"[Sample pages {c.page_start}-{c.page_end}]\n{c.text[:450]}"
        for c in sampled
    )
    user_prompt = (
        f"Document title: {document_title}\n\n"
        f"Detected headings:\n{heading_section}\n\n"
        f"Representative excerpts:\n<study_excerpts>\n{sample_section}\n</study_excerpts>"
    )

    outline_items: list[TopicOutlineItem]
    if has_llm_credentials(settings):
        try:
            gateway = LLMGateway(settings=settings)
            response, _ = await gateway.complete_structured(
                user_id=user_id,
                purpose="topic_outline",
                prompt_version=TOPIC_OUTLINE_V1_VERSION,
                tier="fast",
                system=TOPIC_OUTLINE_V1_SYSTEM,
                user_prompt=user_prompt,
                response_model=TopicOutlineResponse,
                temperature=0.1,
                max_tokens=1800,
            )
            outline_items = response.topics
        except Exception as exc:
            logger.warning(
                "topic_llm_extraction_failed_using_headings",
                exc_type=type(exc).__name__,
            )
            outline_items = _fallback_topics_from_document(document_title, headings, chunks)
    else:
        logger.warning("topic_extraction_no_llm_key_fallback", provider=settings.llm_provider)
        outline_items = _fallback_topics_from_document(document_title, headings, chunks)

    topics = _dedupe_slugs(outline_items)
    if not topics:
        return [], [None] * len(chunks)

    topic_texts = [
        f"{topic.name}: {topic.description}" if topic.description else topic.name
        for topic in topics
    ]
    topic_vectors = await embed_texts_async(embedder, topic_texts)

    chunk_mat = np.asarray(chunk_embeddings, dtype=np.float32)
    topic_mat = np.asarray(topic_vectors, dtype=np.float32)
    # Embeddings are L2-normalized, so matrix multiplication yields cosine similarity.
    similarities = chunk_mat @ topic_mat.T
    best_indices = np.argmax(similarities, axis=1).tolist()
    assigned_topic_ids: list[uuid.UUID | None] = [topics[int(idx)].id for idx in best_indices]

    return topics, assigned_topic_ids

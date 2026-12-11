from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

from app.rag.normalize import NormalizedPage

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
_NUMBERED_HEADING_RE = re.compile(r"^(?:chapter|section|unit|part)?\s*\d+(?:\.\d+)*[:.)]?\s+\S+", re.I)


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    page_start: int
    page_end: int
    text: str
    token_count: int
    extraction_method: str
    content_hash: str


@dataclass(frozen=True)
class _AtomicUnit:
    page_number: int
    extraction_method: str
    text: str
    tokens: int
    is_heading: bool


def estimate_tokens(text: str) -> int:
    """Estimate subword token count deterministically without requiring network tokenizers."""
    stripped = text.strip()
    if not stripped:
        return 0
    word_est = math.ceil(len(stripped.split()) * 1.33)
    char_est = math.ceil(len(stripped) / 4)
    return max(1, word_est, char_est)


def _is_heading_block(block: str) -> bool:
    lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
    if len(lines) != 1:
        return False
    line = lines[0]
    if len(line) > 100 or line.endswith("."):
        return False
    if line.startswith("#"):
        return True
    if _NUMBERED_HEADING_RE.match(line):
        return True
    alpha_chars = [ch for ch in line if ch.isalpha()]
    if len(alpha_chars) >= 4 and sum(ch.isupper() for ch in alpha_chars) / len(alpha_chars) >= 0.8:
        return True
    return False


def _split_oversized_segment(segment: str, max_tokens: int) -> list[str]:
    if estimate_tokens(segment) <= max_tokens:
        return [segment]

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(segment) if s.strip()]
    if len(sentences) > 1:
        grouped: list[str] = []
        current: list[str] = []
        current_tokens = 0
        for sentence in sentences:
            s_tokens = estimate_tokens(sentence)
            if s_tokens > max_tokens:
                if current:
                    grouped.append(" ".join(current))
                    current = []
                    current_tokens = 0
                grouped.extend(_split_by_words(sentence, max_tokens))
                continue
            if current and current_tokens + s_tokens > max_tokens:
                grouped.append(" ".join(current))
                current = [sentence]
                current_tokens = s_tokens
            else:
                current.append(sentence)
                current_tokens += s_tokens
        if current:
            grouped.append(" ".join(current))
        return grouped

    return _split_by_words(segment, max_tokens)


def _split_by_words(text: str, max_tokens: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    max_words = max(20, int(max_tokens / 1.35))
    return [" ".join(words[i : i + max_words]) for i in range(0, len(words), max_words)]


def _page_to_units(page: NormalizedPage, target_tokens: int) -> list[_AtomicUnit]:
    if not page.text.strip():
        return []

    units: list[_AtomicUnit] = []
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", page.text) if p.strip()]

    for para in paragraphs:
        heading = _is_heading_block(para)
        if heading:
            units.append(
                _AtomicUnit(
                    page_number=page.page_number,
                    extraction_method=page.extraction_method,
                    text=para,
                    tokens=estimate_tokens(para),
                    is_heading=True,
                )
            )
            continue

        for part in _split_oversized_segment(para, target_tokens):
            units.append(
                _AtomicUnit(
                    page_number=page.page_number,
                    extraction_method=page.extraction_method,
                    text=part,
                    tokens=estimate_tokens(part),
                    is_heading=False,
                )
            )
    return units


def _build_overlap_tail(units: list[_AtomicUnit], overlap_tokens: int) -> list[_AtomicUnit]:
    if overlap_tokens <= 0 or not units:
        return []
    tail: list[_AtomicUnit] = []
    total = 0
    for unit in reversed(units):
        if total + unit.tokens > overlap_tokens and tail:
            break
        tail.append(unit)
        total += unit.tokens
        if total >= overlap_tokens:
            break
    tail.reverse()
    return tail


def _finalize_chunk(chunk_index: int, units: list[_AtomicUnit]) -> TextChunk:
    joined_text = "\n\n".join(unit.text for unit in units).strip()
    page_start = min(unit.page_number for unit in units)
    page_end = max(unit.page_number for unit in units)
    extraction_method = "ocr" if any(unit.extraction_method == "ocr" for unit in units) else "native"
    content_hash = hashlib.sha256(joined_text.encode("utf-8")).hexdigest()
    return TextChunk(
        chunk_index=chunk_index,
        page_start=page_start,
        page_end=page_end,
        text=joined_text,
        token_count=estimate_tokens(joined_text),
        extraction_method=extraction_method,
        content_hash=content_hash,
    )


def chunk_document_pages(
    pages: list[NormalizedPage],
    *,
    target_tokens: int = 400,
    overlap_tokens: int = 60,
) -> list[TextChunk]:
    """Chunk normalized pages into ~400-token chunks with 60-token overlap and page provenance."""
    all_units: list[_AtomicUnit] = []
    for page in pages:
        all_units.extend(_page_to_units(page, target_tokens))

    if not all_units:
        return []

    chunks: list[TextChunk] = []
    buffer: list[_AtomicUnit] = []
    buffer_tokens = 0
    heading_flush_min = max(120, int(target_tokens * 0.45))

    for unit in all_units:
        should_flush_for_heading = unit.is_heading and buffer and buffer_tokens >= heading_flush_min
        should_flush_for_size = buffer and (buffer_tokens + unit.tokens > target_tokens)

        if should_flush_for_heading or should_flush_for_size:
            chunks.append(_finalize_chunk(len(chunks), buffer))
            if should_flush_for_heading:
                buffer = []
                buffer_tokens = 0
            else:
                overlap = _build_overlap_tail(buffer, overlap_tokens)
                buffer = overlap
                buffer_tokens = sum(item.tokens for item in overlap)

        buffer.append(unit)
        buffer_tokens += unit.tokens

    if buffer:
        chunks.append(_finalize_chunk(len(chunks), buffer))

    return chunks

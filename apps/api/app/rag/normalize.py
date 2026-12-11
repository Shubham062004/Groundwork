from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from app.rag.extraction import ExtractedPage

_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z])-\s*\n\s*([a-z])")
_HORIZONTAL_WS_RE = re.compile(r"[ \t\u00a0\f\v]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_DIGIT_RE = re.compile(r"\d+")


@dataclass(frozen=True)
class NormalizedPage:
    page_number: int
    text: str
    extraction_method: str
    ocr_confidence: float | None
    char_count: int


def _normalize_margin_signature(line: str) -> str:
    """Normalize a candidate header/footer line by collapsing whitespace and masking page numbers."""
    collapsed = _HORIZONTAL_WS_RE.sub(" ", line).strip().lower()
    return _DIGIT_RE.sub("#", collapsed)


def normalize_page_text(raw_text: str) -> str:
    """Normalize line endings, de-hyphenate line breaks, and collapse whitespace."""
    if not raw_text:
        return ""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_BREAK_RE.sub(r"\1\2", text)

    lines: list[str] = []
    for raw_line in text.split("\n"):
        cleaned_line = _HORIZONTAL_WS_RE.sub(" ", raw_line).strip()
        lines.append(cleaned_line)

    joined = "\n".join(lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def _detect_repeated_margin_lines(page_lines_list: list[list[str]]) -> set[str]:
    """Identify header/footer signatures appearing on >60% of pages."""
    total_pages = len(page_lines_list)
    if total_pages < 3:
        return set()

    signature_pages: Counter[str] = Counter()
    for lines in page_lines_list:
        non_empty = [ln for ln in lines if ln.strip()]
        if not non_empty:
            continue
        candidates = non_empty[:2] + non_empty[-2:]
        seen_on_page: set[str] = set()
        for line in candidates:
            if len(line) > 120:
                continue
            sig = _normalize_margin_signature(line)
            if sig and sig not in seen_on_page:
                seen_on_page.add(sig)
                signature_pages[sig] += 1

    threshold = total_pages * 0.6
    return {sig for sig, count in signature_pages.items() if count > threshold}


def normalize_document_pages(pages: list[ExtractedPage]) -> list[NormalizedPage]:
    """Normalize all extracted pages and strip repeated headers/footers while keeping page bounds."""
    pre_normalized = [normalize_page_text(page.text) for page in pages]
    split_lines = [text.split("\n") for text in pre_normalized]
    repeated_signatures = _detect_repeated_margin_lines(split_lines)

    normalized_pages: list[NormalizedPage] = []
    for page, lines in zip(pages, split_lines, strict=True):
        if repeated_signatures:
            filtered_lines: list[str] = []
            non_empty_indices = [idx for idx, ln in enumerate(lines) if ln.strip()]
            margin_indices = set(non_empty_indices[:2] + non_empty_indices[-2:])
            for idx, line in enumerate(lines):
                if (
                    idx in margin_indices
                    and len(line) <= 120
                    and _normalize_margin_signature(line) in repeated_signatures
                ):
                    continue
                filtered_lines.append(line)
            final_text = _MULTI_NEWLINE_RE.sub("\n\n", "\n".join(filtered_lines)).strip()
        else:
            final_text = "\n".join(lines).strip()

        normalized_pages.append(
            NormalizedPage(
                page_number=page.page_number,
                text=final_text,
                extraction_method=page.extraction_method,
                ocr_confidence=page.ocr_confidence,
                char_count=len(final_text),
            )
        )

    return normalized_pages

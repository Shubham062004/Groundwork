from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import fitz

from app.rag.ocr import ocr_pdf_page

_MIN_MEANINGFUL_CHARS = 50
_IMAGE_AREA_DOMINANT_RATIO = 0.75
_IMAGE_TEXT_OVERRIDE_CHARS = 180


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str
    extraction_method: Literal["native", "ocr"]
    ocr_confidence: float | None
    char_count: int


@dataclass(frozen=True)
class DocumentExtractionResult:
    pages: list[ExtractedPage]
    ocr_page_count: int
    mean_ocr_confidence: float | None
    ocr_warning: str | None


def _meaningful_char_count(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def _image_coverage_ratio(page: fitz.Page) -> float:
    page_area = float(page.rect.get_area())
    if page_area <= 0.0:
        return 0.0
    covered = 0.0
    for info in page.get_image_info(xrefs=False):
        bbox = info.get("bbox")
        if not bbox:
            continue
        rect = fitz.Rect(bbox) & page.rect
        if not rect.is_empty:
            covered += float(rect.get_area())
    return min(1.0, covered / page_area)


def _needs_ocr(page: fitz.Page, native_text: str) -> bool:
    meaningful = _meaningful_char_count(native_text)
    if meaningful < _MIN_MEANINGFUL_CHARS:
        return True
    if meaningful < _IMAGE_TEXT_OVERRIDE_CHARS and _image_coverage_ratio(page) >= _IMAGE_AREA_DOMINANT_RATIO:
        return True
    return False


def extract_pdf_pages(
    pdf_path: Path,
    *,
    ocr_dpi: int = 300,
    ocr_page_timeout_seconds: int = 30,
    ocr_low_confidence_threshold: float = 60.0,
    tesseract_cmd: str | None = None,
) -> DocumentExtractionResult:
    """Extract text page-by-page using PyMuPDF with Tesseract OCR fallback for scanned pages."""
    extracted_pages: list[ExtractedPage] = []
    ocr_confidences: list[float] = []
    ocr_page_count = 0
    timed_out_pages: list[int] = []

    with fitz.open(str(pdf_path)) as pdf:
        for index in range(pdf.page_count):
            page = pdf[index]
            page_number = index + 1
            native_text = page.get_text("text", sort=True) or ""

            if _needs_ocr(page, native_text):
                ocr_page_count += 1
                ocr_out = ocr_pdf_page(
                    page,
                    dpi=ocr_dpi,
                    timeout_seconds=ocr_page_timeout_seconds,
                    tesseract_cmd=tesseract_cmd,
                )
                chosen_text = ocr_out.text if len(ocr_out.text.strip()) >= len(native_text.strip()) else native_text
                if ocr_out.timed_out:
                    timed_out_pages.append(page_number)
                if ocr_out.confidence is not None:
                    ocr_confidences.append(ocr_out.confidence)
                extracted_pages.append(
                    ExtractedPage(
                        page_number=page_number,
                        text=chosen_text,
                        extraction_method="ocr",
                        ocr_confidence=ocr_out.confidence,
                        char_count=len(chosen_text),
                    )
                )
            else:
                extracted_pages.append(
                    ExtractedPage(
                        page_number=page_number,
                        text=native_text,
                        extraction_method="native",
                        ocr_confidence=None,
                        char_count=len(native_text),
                    )
                )

    mean_conf = (
        round(sum(ocr_confidences) / len(ocr_confidences), 2)
        if ocr_confidences
        else None
    )

    warnings: list[str] = []
    if mean_conf is not None and mean_conf < ocr_low_confidence_threshold:
        warnings.append(
            f"OCR confidence averaged {mean_conf:.0f}% across {ocr_page_count} scanned page(s); "
            "review extracted passages carefully."
        )
    if timed_out_pages:
        sample = ", ".join(str(p) for p in timed_out_pages[:5])
        suffix = "..." if len(timed_out_pages) > 5 else ""
        warnings.append(f"OCR timed out on page(s): {sample}{suffix}.")

    return DocumentExtractionResult(
        pages=extracted_pages,
        ocr_page_count=ocr_page_count,
        mean_ocr_confidence=mean_conf,
        ocr_warning=" ".join(warnings) if warnings else None,
    )

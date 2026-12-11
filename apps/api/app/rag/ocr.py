from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import fitz
import numpy as np
import pytesseract
from numpy.typing import NDArray
from PIL import Image

from app.core.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_WINDOWS_TESSERACT = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")


@dataclass(frozen=True)
class OcrPageOutput:
    text: str
    confidence: float | None
    timed_out: bool = False


def resolve_tesseract_cmd(configured_cmd: str | None) -> str | None:
    """Resolve the Tesseract binary path from config, PATH, or default Windows install."""
    if configured_cmd:
        return configured_cmd
    discovered = shutil.which("tesseract")
    if discovered:
        return discovered
    if _DEFAULT_WINDOWS_TESSERACT.is_file():
        return str(_DEFAULT_WINDOWS_TESSERACT)
    return None


def _otsu_threshold(grayscale: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Compute binary image using Otsu's variance-maximizing global threshold."""
    hist, _ = np.histogram(grayscale.ravel(), bins=256, range=(0, 256))
    total = grayscale.size
    if total == 0:
        return grayscale

    prob = hist.astype(np.float64) / total
    omega = np.cumsum(prob)
    bins = np.arange(256, dtype=np.float64)
    mu = np.cumsum(prob * bins)
    mu_total = mu[-1]

    denom = omega * (1.0 - omega)
    with np.errstate(divide="ignore", invalid="ignore"):
        between = ((mu_total * omega - mu) ** 2) / denom
        between = np.where(denom > 0, between, 0.0)

    threshold = int(np.argmax(between))
    result: NDArray[np.uint8] = np.where(grayscale > threshold, 255, 0).astype(np.uint8)
    return result


def _assemble_text_from_tsv(data: dict[str, list[Any]]) -> tuple[str, float | None]:
    """Rebuild structured text lines from pytesseract word data and compute mean confidence."""
    lines: dict[tuple[int, int, int], list[str]] = {}
    confidences: list[float] = []

    n = len(data.get("text", []))
    for i in range(n):
        word = str(data["text"][i]).strip()
        if not word:
            continue
        key = (
            int(data["block_num"][i]),
            int(data["par_num"][i]),
            int(data["line_num"][i]),
        )
        lines.setdefault(key, []).append(word)

        raw_conf = data["conf"][i]
        try:
            conf_val = float(raw_conf)
            if conf_val >= 0.0:
                confidences.append(conf_val)
        except (TypeError, ValueError):
            continue

    ordered_keys = sorted(lines.keys())
    paragraphs: list[str] = []
    current_para_id: tuple[int, int] | None = None
    current_lines: list[str] = []

    for block_num, par_num, line_num in ordered_keys:
        para_id = (block_num, par_num)
        line_str = " ".join(lines[(block_num, par_num, line_num)])
        if current_para_id is not None and para_id != current_para_id and current_lines:
            paragraphs.append("\n".join(current_lines))
            current_lines = []
        current_para_id = para_id
        current_lines.append(line_str)

    if current_lines:
        paragraphs.append("\n".join(current_lines))

    text = "\n\n".join(paragraphs)
    mean_conf = round(sum(confidences) / len(confidences), 2) if confidences else None
    return text, mean_conf


def ocr_pdf_page(
    page: fitz.Page,
    *,
    dpi: int = 300,
    timeout_seconds: int = 30,
    tesseract_cmd: str | None = None,
) -> OcrPageOutput:
    """Render a PDF page at 300 DPI, grayscale + Otsu threshold, and run Tesseract OCR."""
    cmd = resolve_tesseract_cmd(tesseract_cmd)
    if cmd:
        pytesseract.pytesseract.tesseract_cmd = cmd

    zoom = dpi / 72.0
    pixmap = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    rgb = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
    gray = np.asarray(rgb.convert("L"), dtype=np.uint8)
    binary = Image.fromarray(_otsu_threshold(gray), mode="L")

    try:
        data = pytesseract.image_to_data(
            binary,
            config="--oem 1 --psm 3",
            timeout=timeout_seconds,
            output_type=pytesseract.Output.DICT,
        )
        text, mean_conf = _assemble_text_from_tsv(data)
        return OcrPageOutput(text=text, confidence=mean_conf, timed_out=False)
    except RuntimeError as exc:
        logger.warning("ocr_page_timeout", page_number=page.number + 1, error=str(exc))
        return OcrPageOutput(text="", confidence=0.0, timed_out=True)
    except Exception as exc:
        logger.warning(
            "ocr_page_error",
            page_number=page.number + 1,
            exc_type=type(exc).__name__,
        )
        return OcrPageOutput(text="", confidence=0.0, timed_out=False)

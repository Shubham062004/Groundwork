from __future__ import annotations

import html
import random
import re
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from app.core.config import Settings
from app.core.errors import RateLimitError
from app.core.logging import get_logger
from app.llm import LLMGateway, has_llm_credentials
from app.rag.embeddings import Embedder, embed_texts_async, get_embedder
from app.rag.exam_planner import PlannedSlot, SourceChunkCandidate
from app.rag.prompts.exams import (
    MCQ_GENERATE_V1_SYSTEM,
    MCQ_GENERATE_V1_VERSION,
    MCQ_VERIFY_V1_SYSTEM,
    MCQ_VERIFY_V1_VERSION,
)

logger = get_logger(__name__)

_OPTION_KEYS = ("A", "B", "C", "D")
_BANNED_OPTION_RE = re.compile(
    r"\b(?:all|none|both)\s+of\s+the\s+above\b|\ball\s+listed\b",
    re.I,
)
_SOURCE_REF_RE = re.compile(
    r"\b(?:on\s+page\s+\d+|according\s+to\s+the\s+(?:text|passage|chunk|source)|in\s+the\s+excerpt)\b",
    re.I,
)
_DUPLICATE_COSINE_THRESHOLD = 0.92
_QUOTE_FUZZ_THRESHOLD = 90.0


class GeneratedOptionItem(BaseModel):
    key: Literal["A", "B", "C", "D"]
    text: str = Field(min_length=1, max_length=500)


class GeneratedMCQItem(BaseModel):
    slot_index: int
    prompt: str = Field(min_length=10, max_length=1500)
    options: list[GeneratedOptionItem] = Field(min_length=4, max_length=4)
    correct_key: Literal["A", "B", "C", "D"]
    explanation: str = Field(min_length=10, max_length=1500)
    difficulty: Literal["easy", "medium", "hard"]
    source_chunk_ids: list[uuid.UUID] = Field(min_length=1)
    supporting_quote: str = Field(min_length=10, max_length=1000)


class GeneratedMCQBatch(BaseModel):
    questions: list[GeneratedMCQItem] = Field(min_length=1, max_length=10)


class BlindVerifyResponse(BaseModel):
    selected_key: Literal["A", "B", "C", "D"] | None = None
    single_unambiguous_answer: bool
    reason: str = Field(default="", max_length=500)


@dataclass(frozen=True)
class VerifiedMCQ:
    slot_index: int
    prompt: str
    options: list[dict[str, str]]
    correct_key: str
    explanation: str
    difficulty: str
    topic_id: uuid.UUID | None
    generator_model: str
    prompt_version: str
    verifier_passed: bool
    sources: list[SourceChunkCandidate]
    supporting_quote: str


def _format_slot_prompt(slots: list[PlannedSlot]) -> str:
    parts: list[str] = []
    for slot in slots:
        chunk_blocks = "\n".join(
            f'<chunk id="{c.chunk_id}" pages="{c.page_start}-{c.page_end}">\n'
            f"{html.escape(c.text, quote=False)}\n</chunk>"
            for c in slot.chunks
        )
        topic_hint = slot.topic_name or "General"
        parts.append(
            f"### Slot {slot.slot_index} (target difficulty: {slot.difficulty}, topic: {topic_hint})\n"
            f"{chunk_blocks}"
        )
    return "\n\n".join(parts)


def _shuffle_options(
    options: list[GeneratedOptionItem],
    correct_key: str,
    seed: str,
) -> tuple[list[dict[str, str]], str]:
    rng = random.Random(seed)
    texts_and_flag = [(opt.text.strip(), opt.key == correct_key) for opt in options]
    rng.shuffle(texts_and_flag)

    shuffled_options: list[dict[str, str]] = []
    final_correct_key = "A"
    for new_key, (opt_text, is_correct) in zip(_OPTION_KEYS, texts_and_flag, strict=True):
        shuffled_options.append({"key": new_key, "text": opt_text})
        if is_correct:
            final_correct_key = new_key
    return shuffled_options, final_correct_key


def _validate_candidate_deterministic(
    item: GeneratedMCQItem,
    slot: PlannedSlot,
) -> tuple[bool, str | None, list[SourceChunkCandidate]]:
    # 1. Options distinct, non-empty, keys A-D, no banned phrasing
    seen_keys = {opt.key for opt in item.options}
    if seen_keys != set(_OPTION_KEYS):
        return False, "invalid_option_keys", []

    normalized_opts = [" ".join(opt.text.split()).lower() for opt in item.options]
    if any(not t for t in normalized_opts) or len(set(normalized_opts)) != 4:
        return False, "duplicate_or_empty_options", []

    if any(_BANNED_OPTION_RE.search(opt.text) for opt in item.options):
        return False, "banned_option_phrase", []

    if _SOURCE_REF_RE.search(item.prompt):
        return False, "source_reference_in_prompt", []

    if item.correct_key not in seen_keys:
        return False, "invalid_correct_key", []

    # 2. Cited chunk IDs must be subset of slot chunks
    slot_chunks_by_id = {c.chunk_id: c for c in slot.chunks}
    cited_chunks = [slot_chunks_by_id[cid] for cid in item.source_chunk_ids if cid in slot_chunks_by_id]
    if len(cited_chunks) != len(item.source_chunk_ids) or not cited_chunks:
        return False, "invalid_source_chunk_ids", []

    # 3. Quote verification via rapidfuzz partial_ratio >= 90
    combined_source_text = " ".join(" ".join(c.text.split()) for c in cited_chunks).lower()
    cleaned_quote = " ".join(item.supporting_quote.split()).lower()
    if len(cleaned_quote) < 10:
        return False, "quote_too_short", []
    score = fuzz.partial_ratio(cleaned_quote, combined_source_text)
    if score < _QUOTE_FUZZ_THRESHOLD:
        return False, "quote_not_found_in_source", []

    return True, None, cited_chunks


async def _is_duplicate_prompt(
    prompt: str,
    *,
    existing_embeddings: list[list[float]],
    embedder: Embedder,
) -> tuple[bool, list[float]]:
    vectors = await embed_texts_async(embedder, [prompt])
    prompt_vec = vectors[0]
    if existing_embeddings:
        mat = np.asarray(existing_embeddings, dtype=np.float32)
        vec = np.asarray(prompt_vec, dtype=np.float32)
        sims = mat @ vec
        if float(np.max(sims)) >= _DUPLICATE_COSINE_THRESHOLD:
            return True, prompt_vec
    return False, prompt_vec


async def _blind_verify_question(
    *,
    gateway: LLMGateway,
    user_id: uuid.UUID,
    prompt: str,
    shuffled_options: list[dict[str, str]],
    expected_key: str,
    cited_chunks: list[SourceChunkCandidate],
) -> tuple[bool, str | None]:
    passages = "\n\n".join(html.escape(c.text, quote=False) for c in cited_chunks)
    options_block = "\n".join(f"{opt['key']}. {opt['text']}" for opt in shuffled_options)
    user_prompt = (
        f"Source passage:\n<source>\n{passages}\n</source>\n\n"
        f"Question:\n{prompt}\n\n"
        f"Options:\n{options_block}"
    )
    try:
        result, _ = await gateway.complete_structured(
            user_id=user_id,
            purpose="mcq_verify",
            prompt_version=MCQ_VERIFY_V1_VERSION,
            tier="quality",
            system=MCQ_VERIFY_V1_SYSTEM,
            user_prompt=user_prompt,
            response_model=BlindVerifyResponse,
            temperature=0.0,
            max_tokens=400,
        )
    except RateLimitError:
        raise
    except Exception as exc:
        logger.warning("mcq_blind_verify_error", exc_type=type(exc).__name__)
        return False, "verifier_error"

    if not result.single_unambiguous_answer:
        return False, "verifier_ambiguous"
    if result.selected_key != expected_key:
        return False, "verifier_key_mismatch"
    return True, None


async def generate_verified_mcqs_batch(
    *,
    settings: Settings,
    user_id: uuid.UUID,
    exam_id: uuid.UUID,
    slots: list[PlannedSlot],
    existing_prompt_embeddings: list[list[float]],
    embedder: Embedder | None = None,
    on_slot_processed: Callable[[int, int], Awaitable[None]] | None = None,
) -> tuple[list[VerifiedMCQ], list[PlannedSlot], Counter[str]]:
    """Generate, validate, dedupe, shuffle, and blind-verify a batch of MCQ slots."""
    if not slots:
        return [], [], Counter()

    if not has_llm_credentials(settings):
        raise RuntimeError(
            "No LLM provider credentials configured; set ANTHROPIC_API_KEY, OPENAI_API_KEY, or Ollama."
        )

    resolved_embedder = embedder or get_embedder(settings)
    gateway = LLMGateway(settings=settings)
    model_used = gateway.resolve_model("quality")

    accepted: list[VerifiedMCQ] = []
    failed_slots: list[PlannedSlot] = []
    rejections: Counter[str] = Counter()

    for batch_start in range(0, len(slots), 5):
        batch = slots[batch_start : batch_start + 5]
        user_prompt = (
            "Generate one multiple-choice question for each slot below.\n\n"
            f"{_format_slot_prompt(batch)}"
        )
        try:
            batch_res, _ = await gateway.complete_structured(
                user_id=user_id,
                purpose="mcq_generate",
                prompt_version=MCQ_GENERATE_V1_VERSION,
                tier="quality",
                system=MCQ_GENERATE_V1_SYSTEM,
                user_prompt=user_prompt,
                response_model=GeneratedMCQBatch,
                temperature=0.25,
                max_tokens=3600,
            )
            by_slot = {q.slot_index: q for q in batch_res.questions}
        except RateLimitError:
            raise
        except Exception as exc:
            logger.warning("mcq_batch_generation_failed", exc_type=type(exc).__name__)
            for slot in batch:
                rejections["generator_error"] += 1
                failed_slots.append(slot)
                if on_slot_processed is not None:
                    await on_slot_processed(len(accepted), batch_start + batch.index(slot) + 1)
            continue

        for offset, slot in enumerate(batch):
            candidate = by_slot.get(slot.slot_index)
            if candidate is None:
                rejections["missing_slot_output"] += 1
                failed_slots.append(slot)
                if on_slot_processed is not None:
                    await on_slot_processed(len(accepted), batch_start + offset + 1)
                continue

            ok_det, reason, cited_chunks = _validate_candidate_deterministic(candidate, slot)
            if not ok_det:
                rejections[reason or "deterministic_failed"] += 1
                failed_slots.append(slot)
                if on_slot_processed is not None:
                    await on_slot_processed(len(accepted), batch_start + offset + 1)
                continue

            is_dup, prompt_vec = await _is_duplicate_prompt(
                candidate.prompt,
                existing_embeddings=existing_prompt_embeddings,
                embedder=resolved_embedder,
            )
            if is_dup:
                rejections["duplicate_prompt"] += 1
                failed_slots.append(slot)
                if on_slot_processed is not None:
                    await on_slot_processed(len(accepted), batch_start + offset + 1)
                continue

            shuffled_opts, shuffled_key = _shuffle_options(
                candidate.options,
                candidate.correct_key,
                seed=f"{exam_id}:{slot.slot_index}:{len(existing_prompt_embeddings)}",
            )

            ok_verify, verify_reason = await _blind_verify_question(
                gateway=gateway,
                user_id=user_id,
                prompt=candidate.prompt,
                shuffled_options=shuffled_opts,
                expected_key=shuffled_key,
                cited_chunks=cited_chunks,
            )
            if not ok_verify:
                rejections[verify_reason or "verifier_rejected"] += 1
                failed_slots.append(slot)
                if on_slot_processed is not None:
                    await on_slot_processed(len(accepted), batch_start + offset + 1)
                continue

            existing_prompt_embeddings.append(prompt_vec)
            accepted.append(
                VerifiedMCQ(
                    slot_index=slot.slot_index,
                    prompt=" ".join(candidate.prompt.split()),
                    options=shuffled_opts,
                    correct_key=shuffled_key,
                    explanation=" ".join(candidate.explanation.split()),
                    difficulty=slot.difficulty,
                    topic_id=slot.topic_id,
                    generator_model=model_used,
                    prompt_version=MCQ_GENERATE_V1_VERSION,
                    verifier_passed=True,
                    sources=cited_chunks,
                    supporting_quote=" ".join(candidate.supporting_quote.split()),
                )
            )
            if on_slot_processed is not None:
                await on_slot_processed(len(accepted), batch_start + offset + 1)

    return accepted, failed_slots, rejections

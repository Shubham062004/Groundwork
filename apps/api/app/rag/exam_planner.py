from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chunk import Chunk
from app.models.document import Document
from app.models.topic import Topic

DifficultyLevel = Literal["easy", "medium", "hard"]


@dataclass(frozen=True)
class SourceChunkCandidate:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    topic_id: uuid.UUID | None
    topic_name: str | None
    chunk_index: int
    page_start: int
    page_end: int
    text: str
    token_count: int


@dataclass(frozen=True)
class PlannedSlot:
    slot_index: int
    topic_id: uuid.UUID | None
    topic_name: str | None
    difficulty: DifficultyLevel
    chunks: list[SourceChunkCandidate]


def _allocate_counts_largest_remainder(
    weights: dict[uuid.UUID | None, float],
    total: int,
) -> dict[uuid.UUID | None, int]:
    """Allocate `total` integer slots across buckets proportionally using Hamilton's method."""
    if not weights or total <= 0:
        return {}
    positive = {k: max(0.0, v) for k, v in weights.items()}
    weight_sum = sum(positive.values())
    if weight_sum <= 0:
        even = total // len(positive)
        remainder = total - even * len(positive)
        alloc = {k: even for k in positive}
        for idx, k in enumerate(positive):
            if idx < remainder:
                alloc[k] += 1
        return alloc

    quotas = {k: (v / weight_sum) * total for k, v in positive.items()}
    floors = {k: int(q) for k, q in quotas.items()}
    remaining = total - sum(floors.values())
    remainders = sorted(
        quotas.keys(),
        key=lambda k: (quotas[k] - floors[k], positive[k]),
        reverse=True,
    )
    for k in remainders[:remaining]:
        floors[k] += 1
    return floors


def _build_difficulty_sequence(
    difficulty_mix: dict[str, int],
    total: int,
) -> list[DifficultyLevel]:
    raw_weights: dict[DifficultyLevel, float] = {
        "easy": float(max(0, difficulty_mix.get("easy", 30))),
        "medium": float(max(0, difficulty_mix.get("medium", 50))),
        "hard": float(max(0, difficulty_mix.get("hard", 20))),
    }
    if sum(raw_weights.values()) <= 0:
        raw_weights = {"easy": 30.0, "medium": 50.0, "hard": 20.0}

    counts = _allocate_counts_largest_remainder(
        {k: v for k, v in raw_weights.items()},  # type: ignore[misc]
        total,
    )
    easy_n = counts.get("easy", 0)  # type: ignore[call-overload]
    med_n = counts.get("medium", 0)  # type: ignore[call-overload]
    hard_n = counts.get("hard", 0)  # type: ignore[call-overload]

    # Interleave difficulties evenly across the exam instead of grouping all easy first.
    pool: list[tuple[DifficultyLevel, int]] = [
        ("medium", med_n),
        ("easy", easy_n),
        ("hard", hard_n),
    ]
    sequence: list[DifficultyLevel] = []
    while len(sequence) < total:
        progressed = False
        for idx, (level, count) in enumerate(pool):
            if count > 0 and len(sequence) < total:
                sequence.append(level)
                pool[idx] = (level, count - 1)
                progressed = True
        if not progressed:
            break
    return sequence


def _spread_select(
    candidates: list[SourceChunkCandidate],
    count: int,
    *,
    used_chunk_ids: set[uuid.UUID],
    avoid_chunk_ids: set[uuid.UUID],
) -> list[SourceChunkCandidate]:
    """Select `count` chunks spread evenly across document/chunk order, avoiding prior chunks."""
    if count <= 0 or not candidates:
        return []

    fresh = [
        c for c in candidates if c.chunk_id not in used_chunk_ids and c.chunk_id not in avoid_chunk_ids
    ]
    fallback_fresh = [c for c in candidates if c.chunk_id not in used_chunk_ids]
    ordered = fresh if len(fresh) >= count else fallback_fresh
    if not ordered:
        ordered = [c for c in candidates if c.chunk_id not in used_chunk_ids] or candidates

    if len(ordered) <= count:
        return ordered[:count]

    step = len(ordered) / count
    chosen: list[SourceChunkCandidate] = []
    for idx in range(count):
        pos = min(len(ordered) - 1, int((idx + 0.5) * step))
        candidate = ordered[pos]
        if candidate not in chosen:
            chosen.append(candidate)
    # Fill if rounding collided
    for candidate in ordered:
        if len(chosen) >= count:
            break
        if candidate not in chosen:
            chosen.append(candidate)
    return chosen[:count]


async def load_candidate_chunks(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    topic_ids: list[uuid.UUID] | None = None,
) -> list[SourceChunkCandidate]:
    """Load ordered chunks from ready documents owned by user_id (optionally filtered by topic)."""
    if not document_ids:
        return []

    stmt = (
        select(Chunk, Document.title, Topic.name)
        .join(Document, Chunk.document_id == Document.id)
        .outerjoin(Topic, Chunk.topic_id == Topic.id)
        .where(
            Chunk.user_id == user_id,
            Chunk.document_id.in_(document_ids),
            Document.user_id == user_id,
            Document.status == "ready",
            Document.deleted_at.is_(None),
        )
        .order_by(Chunk.document_id.asc(), Chunk.chunk_index.asc())
    )
    if topic_ids:
        stmt = stmt.where(Chunk.topic_id.in_(topic_ids))

    result = await session.execute(stmt)
    candidates: list[SourceChunkCandidate] = []
    for chunk, doc_title, topic_name in result.all():
        candidates.append(
            SourceChunkCandidate(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                document_title=str(doc_title),
                topic_id=chunk.topic_id,
                topic_name=str(topic_name) if topic_name is not None else None,
                chunk_index=chunk.chunk_index,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                text=chunk.text,
                token_count=chunk.token_count,
            )
        )
    return candidates


async def plan_exam_slots(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID],
    topic_ids: list[uuid.UUID] | None,
    question_count: int,
    difficulty_mix: dict[str, int],
    mode: str = "standard",
    topic_weights: dict[uuid.UUID, float] | None = None,
    avoid_chunk_ids: set[uuid.UUID] | None = None,
) -> list[PlannedSlot]:
    """Allocate exam slots across topics/weakness and pick spread source chunks."""
    candidates = await load_candidate_chunks(
        session,
        user_id=user_id,
        document_ids=document_ids,
        topic_ids=topic_ids or None,
    )
    if not candidates:
        return []

    all_doc_chunks = (
        candidates
        if not topic_ids
        else await load_candidate_chunks(session, user_id=user_id, document_ids=document_ids)
    )
    by_doc_and_idx: dict[tuple[uuid.UUID, int], SourceChunkCandidate] = {
        (c.document_id, c.chunk_index): c for c in all_doc_chunks
    }

    by_topic: dict[uuid.UUID | None, list[SourceChunkCandidate]] = {}
    for cand in candidates:
        by_topic.setdefault(cand.topic_id, []).append(cand)

    if mode == "practice" and topic_weights:
        weights: dict[uuid.UUID | None, float] = {
            tid: float(topic_weights.get(tid, 0.2) if tid is not None else 0.1)
            for tid in by_topic
        }
    else:
        weights = {tid: float(len(items)) for tid, items in by_topic.items()}

    allocation = _allocate_counts_largest_remainder(weights, question_count)
    difficulties = _build_difficulty_sequence(difficulty_mix, question_count)

    used_chunk_ids: set[uuid.UUID] = set()
    avoid_set = avoid_chunk_ids or set()
    slots: list[PlannedSlot] = []
    diff_cursor = 0

    for topic_id, slot_count in allocation.items():
        if slot_count <= 0:
            continue
        topic_candidates = by_topic.get(topic_id, [])
        selected = _spread_select(
            topic_candidates,
            slot_count,
            used_chunk_ids=used_chunk_ids,
            avoid_chunk_ids=avoid_set,
        )
        # If a topic has fewer chunks than requested slots, cycle cleanly over topic chunks.
        while len(selected) < slot_count and topic_candidates:
            selected.append(topic_candidates[len(selected) % len(topic_candidates)])

        for primary in selected[:slot_count]:
            used_chunk_ids.add(primary.chunk_id)
            bundle = [primary]
            if primary.token_count < 180:
                neighbor = by_doc_and_idx.get((primary.document_id, primary.chunk_index + 1))
                if neighbor is not None:
                    bundle.append(neighbor)

            difficulty = difficulties[diff_cursor] if diff_cursor < len(difficulties) else "medium"
            diff_cursor += 1
            slots.append(
                PlannedSlot(
                    slot_index=len(slots) + 1,
                    topic_id=primary.topic_id,
                    topic_name=primary.topic_name,
                    difficulty=difficulty,
                    chunks=bundle,
                )
            )

    return slots

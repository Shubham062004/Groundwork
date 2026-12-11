from __future__ import annotations

import asyncio
import shutil
import tempfile
import time
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import fitz
from sqlalchemy import delete, select
from sqlalchemy.orm import selectinload

from app.api.routes.health import WORKER_HEARTBEAT_KEY
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import session_scope
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.exam import Exam
from app.models.exam_attempt import ExamAttempt
from app.models.question import Question
from app.models.question_source import QuestionSource
from app.models.topic import Topic
from app.rag.chunking import chunk_document_pages
from app.rag.embeddings import embed_texts_async, get_embedder
from app.rag.exam_planner import PlannedSlot, plan_exam_slots
from app.rag.extraction import extract_pdf_pages
from app.rag.mcq_generator import VerifiedMCQ, generate_verified_mcqs_batch
from app.rag.normalize import normalize_document_pages
from app.rag.topics import extract_topics_and_assign_chunks
from app.rag.vector_store import PgVectorStore
from app.repositories.attempt_repository import AttemptRepository
from app.repositories.document_page_repository import DocumentPageRepository
from app.repositories.exam_repository import ExamRepository
from app.repositories.processing_job_repository import ProcessingJobRepository
from app.repositories.topic_repository import TopicRepository
from app.services.attempt_service import DEADLINE_GRACE_SECONDS, score_attempt_deterministic
from app.services.mastery import recompute_user_topic_mastery
from app.services.recommendation_service import sync_recommendations_for_user
from app.storage import get_storage

logger = get_logger(__name__)

_HEARTBEAT_TTL_SECONDS = 180


async def record_worker_heartbeat(ctx: dict[str, Any]) -> None:
    """Write the current worker epoch timestamp to Redis for /api/v1/health."""
    redis = ctx.get("redis")
    if redis is not None:
        await redis.set(WORKER_HEARTBEAT_KEY, str(time.time()), ex=_HEARTBEAT_TTL_SECONDS)


async def heartbeat(ctx: dict[str, Any]) -> None:
    """Periodic cron job refreshing the worker heartbeat key."""
    await record_worker_heartbeat(ctx)


async def _set_job_stage(
    job_id: uuid.UUID,
    *,
    stage: str,
    progress: int,
    metrics: dict[str, Any],
) -> None:
    async with session_scope() as session:
        repo = ProcessingJobRepository(session)
        job = await repo.get_by_id(job_id)
        if job is not None:
            await repo.update_stage(job, stage=stage, progress=progress, metrics_json=metrics)


async def process_document(
    ctx: dict[str, Any],
    document_id_str: str,
    job_id_str: str,
) -> dict[str, Any]:
    """Run staged ingestion for an uploaded PDF document."""
    await record_worker_heartbeat(ctx)
    settings = get_settings()
    storage = get_storage(settings)
    document_id = uuid.UUID(document_id_str)
    job_id = uuid.UUID(job_id_str)

    stage_seconds: dict[str, float] = {}
    metrics: dict[str, Any] = {"stage_seconds": stage_seconds}

    async with session_scope() as session:
        doc_res = await session.execute(select(Document).where(Document.id == document_id))
        doc = doc_res.scalar_one_or_none()
        if doc is None or doc.deleted_at is not None:
            logger.info("process_document_skipped_missing", document_id=document_id_str)
            return {"status": "skipped"}

        job_repo = ProcessingJobRepository(session)
        job = await job_repo.get_by_id(job_id)
        if job is None:
            return {"status": "missing_job"}

        doc.status = "processing"
        doc.error_code = None
        doc.error_message = None
        doc.ocr_warning = None
        await job_repo.mark_running(job)
        storage_key = doc.storage_key
        user_id = doc.user_id
        doc_title = doc.title

    tmp_dir = Path(tempfile.mkdtemp(prefix="gw_ingest_"))
    tmp_path = tmp_dir / "document.pdf"

    try:
        # 1. Validating & downloading
        t0 = time.perf_counter()
        await _set_job_stage(job_id, stage="validating", progress=5, metrics=metrics)
        await storage.download_to_path(storage_key, tmp_path)

        def _validate_pdf_file() -> int:
            with fitz.open(str(tmp_path)) as pdf:
                if pdf.is_encrypted or pdf.needs_pass:
                    raise ValueError("PDF is encrypted")
                return int(pdf.page_count)

        page_count = await asyncio.to_thread(_validate_pdf_file)
        stage_seconds["validating"] = round(time.perf_counter() - t0, 3)
        metrics["pages"] = page_count

        # 2. Native text extraction + OCR fallback
        t_extract = time.perf_counter()
        await _set_job_stage(job_id, stage="extracting", progress=20, metrics=metrics)
        extraction = await asyncio.to_thread(
            extract_pdf_pages,
            tmp_path,
            ocr_dpi=settings.ocr_dpi,
            ocr_page_timeout_seconds=settings.ocr_page_timeout_seconds,
            ocr_low_confidence_threshold=settings.ocr_low_confidence_threshold,
            tesseract_cmd=settings.tesseract_cmd,
        )
        stage_seconds["extracting"] = round(time.perf_counter() - t_extract, 3)
        metrics["ocr_pages"] = extraction.ocr_page_count
        if extraction.mean_ocr_confidence is not None:
            metrics["mean_ocr_confidence"] = extraction.mean_ocr_confidence

        if extraction.ocr_page_count > 0:
            await _set_job_stage(job_id, stage="ocr", progress=40, metrics=metrics)

        # 3. Normalize text & page-aware chunking
        t_chunk = time.perf_counter()
        await _set_job_stage(job_id, stage="chunking", progress=55, metrics=metrics)
        normalized_pages = await asyncio.to_thread(normalize_document_pages, extraction.pages)
        chunks = await asyncio.to_thread(chunk_document_pages, normalized_pages)
        stage_seconds["chunking"] = round(time.perf_counter() - t_chunk, 3)
        metrics["chunks"] = len(chunks)

        # 4. Generate normalized dense embeddings
        t_embed = time.perf_counter()
        await _set_job_stage(job_id, stage="embedding", progress=70, metrics=metrics)
        embedder = get_embedder(settings)
        embeddings = await embed_texts_async(embedder, [chunk.text for chunk in chunks])
        stage_seconds["embedding"] = round(time.perf_counter() - t_embed, 3)
        metrics["embedding_model"] = embedder.model_name

        # 5. Extract topic outline and assign chunks to closest topic
        t_topics = time.perf_counter()
        await _set_job_stage(job_id, stage="topics", progress=82, metrics=metrics)
        topics, assigned_topic_ids = await extract_topics_and_assign_chunks(
            settings=settings,
            embedder=embedder,
            user_id=user_id,
            document_title=doc_title,
            pages=normalized_pages,
            chunks=chunks,
            chunk_embeddings=embeddings,
        )
        stage_seconds["topics"] = round(time.perf_counter() - t_topics, 3)
        metrics["topics"] = len(topics)

        # 6. Atomic indexing of pages + topics + chunks/vectors
        t_index = time.perf_counter()
        await _set_job_stage(job_id, stage="indexing", progress=92, metrics=metrics)
        async with session_scope() as session:
            page_repo = DocumentPageRepository(session)
            await page_repo.replace_for_document(document_id, normalized_pages)

            topic_repo = TopicRepository(session)
            await topic_repo.replace_auto_topics_for_document(
                document_id=document_id,
                user_id=user_id,
                topics=topics,
            )

            vector_store = PgVectorStore(session)
            await vector_store.replace_document_chunks(
                document_id=document_id,
                user_id=user_id,
                chunks=chunks,
                embeddings=embeddings,
                embedding_model=embedder.model_name,
                topic_ids=assigned_topic_ids,
            )

            doc_res = await session.execute(select(Document).where(Document.id == document_id))
            doc = doc_res.scalar_one_or_none()
            job_repo = ProcessingJobRepository(session)
            job = await job_repo.get_by_id(job_id)
            if doc is not None:
                doc.page_count = page_count
                doc.ocr_page_count = extraction.ocr_page_count
                doc.ocr_warning = extraction.ocr_warning
                doc.status = "ready"
            if job is not None:
                stage_seconds["indexing"] = round(time.perf_counter() - t_index, 3)
                await job_repo.mark_completed(job, metrics_json=metrics)

        logger.info(
            "process_document_completed",
            document_id=document_id_str,
            pages=page_count,
            ocr_pages=extraction.ocr_page_count,
        )
        return {"status": "completed", "metrics": metrics}
    except Exception as exc:
        logger.exception(
            "process_document_failed",
            document_id=document_id_str,
            exc_type=type(exc).__name__,
        )
        async with session_scope() as session:
            doc_res = await session.execute(select(Document).where(Document.id == document_id))
            doc = doc_res.scalar_one_or_none()
            job_repo = ProcessingJobRepository(session)
            job = await job_repo.get_by_id(job_id)
            if doc is not None:
                doc.status = "failed"
                doc.error_code = "INGESTION_FAILED"
                doc.error_message = str(exc)[:500] or "Document processing failed"
            if job is not None:
                await job_repo.mark_failed(
                    job,
                    error=str(exc)[:1000] or type(exc).__name__,
                    metrics_json=metrics,
                )
        raise
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def delete_document_assets(
    ctx: dict[str, Any],
    document_id_str: str,
    user_id_str: str,
    storage_key: str,
) -> dict[str, str]:
    """Delete stored PDF and hard-delete pages, chunks/vectors, and topics after soft-delete."""
    await record_worker_heartbeat(ctx)
    settings = get_settings()
    storage = get_storage(settings)
    document_id = uuid.UUID(document_id_str)
    user_id = uuid.UUID(user_id_str)

    await storage.delete(storage_key)

    async with session_scope() as session:
        await session.execute(
            delete(Chunk).where(Chunk.document_id == document_id, Chunk.user_id == user_id)
        )
        await session.execute(
            delete(DocumentPage).where(DocumentPage.document_id == document_id)
        )
        await session.execute(
            delete(Topic).where(Topic.document_id == document_id, Topic.user_id == user_id)
        )

    logger.info("delete_document_assets_completed", document_id=document_id_str)
    return {"status": "deleted"}


async def _update_exam_progress(
    exam_id: uuid.UUID,
    report: dict[str, Any],
) -> None:
    async with session_scope() as session:
        res = await session.execute(select(Exam).where(Exam.id == exam_id))
        exam = res.scalar_one_or_none()
        if exam is not None:
            exam.generation_report_json = report


async def generate_exam(
    ctx: dict[str, Any],
    exam_id_str: str,
    user_id_str: str,
) -> dict[str, Any]:
    """Generate, validate, dedupe, and blind-verify MCQs for an Exam in draft state."""
    await record_worker_heartbeat(ctx)
    settings = get_settings()
    exam_id = uuid.UUID(exam_id_str)
    user_id = uuid.UUID(user_id_str)

    async with session_scope() as session:
        res = await session.execute(
            select(Exam).where(Exam.id == exam_id, Exam.user_id == user_id)
        )
        exam = res.scalar_one_or_none()
        if exam is None:
            return {"status": "not_found"}
        exam_settings = dict(exam.settings_json)
        exam_mode = exam.mode

    doc_ids = [uuid.UUID(d) for d in exam_settings.get("document_ids", [])]
    topic_ids = [uuid.UUID(t) for t in exam_settings.get("topic_ids", [])]
    question_count = int(exam_settings.get("question_count", 10))
    difficulty_mix = dict(exam_settings.get("difficulty_mix", {}))
    marks_per_question = float(exam_settings.get("marks_per_question", 1.0))
    raw_weights = exam_settings.get("topic_weights") or {}
    topic_weights = (
        {uuid.UUID(k): float(v) for k, v in raw_weights.items()}
        if isinstance(raw_weights, dict) and raw_weights
        else None
    )
    avoid_chunk_ids = {uuid.UUID(c) for c in exam_settings.get("avoid_chunk_ids", [])}

    rejections: Counter[str] = Counter()
    accepted_questions: list[VerifiedMCQ] = []
    existing_prompt_embeddings: list[list[float]] = []
    embedder = get_embedder(settings)

    try:
        async with session_scope() as session:
            initial_slots = await plan_exam_slots(
                session,
                user_id=user_id,
                document_ids=doc_ids,
                topic_ids=topic_ids or None,
                question_count=question_count,
                difficulty_mix=difficulty_mix,
                mode=exam_mode,
                topic_weights=topic_weights,
                avoid_chunk_ids=avoid_chunk_ids,
            )

        if not initial_slots:
            raise ValueError("No candidate chunks found for selected documents/topics")

        for slot in initial_slots:
            for chunk in slot.chunks:
                avoid_chunk_ids.add(chunk.chunk_id)

        pending_slots: list[PlannedSlot] = initial_slots
        rounds_run = 0

        for round_idx in range(3):
            if not pending_slots or len(accepted_questions) >= question_count:
                break
            rounds_run = round_idx + 1
            stage_label = "generating" if round_idx == 0 else f"retrying_round_{round_idx}"

            async def _on_progress(
                batch_accepted: int,
                batch_done: int,
                *,
                current_stage: str = stage_label,
                current_round: int = rounds_run,
            ) -> None:
                total_done = min(question_count, len(accepted_questions) + batch_accepted)
                progress_pct = min(95, 10 + int((total_done / max(1, question_count)) * 85))
                await _update_exam_progress(
                    exam_id,
                    {
                        "stage": current_stage,
                        "progress": progress_pct,
                        "requested": question_count,
                        "accepted": total_done,
                        "completed_slots": min(question_count, len(accepted_questions) + batch_done),
                        "total_slots": question_count,
                        "rounds_run": current_round,
                        "rejected_by_reason": dict(rejections),
                    },
                )

            batch_ok, failed_slots, batch_rejections = await generate_verified_mcqs_batch(
                settings=settings,
                user_id=user_id,
                exam_id=exam_id,
                slots=pending_slots,
                existing_prompt_embeddings=existing_prompt_embeddings,
                embedder=embedder,
                on_slot_processed=_on_progress,
            )
            accepted_questions.extend(batch_ok)
            rejections.update(batch_rejections)

            remaining_needed = question_count - len(accepted_questions)
            if remaining_needed <= 0 or round_idx == 2:
                break

            # Re-plan replacement slots using fresh chunks not yet used.
            async with session_scope() as session:
                replacement_slots = await plan_exam_slots(
                    session,
                    user_id=user_id,
                    document_ids=doc_ids,
                    topic_ids=topic_ids or None,
                    question_count=remaining_needed,
                    difficulty_mix=difficulty_mix,
                    mode=exam_mode,
                    topic_weights=topic_weights,
                    avoid_chunk_ids=avoid_chunk_ids,
                )
            for slot in replacement_slots:
                for chunk in slot.chunks:
                    avoid_chunk_ids.add(chunk.chunk_id)
            pending_slots = replacement_slots or failed_slots[:remaining_needed]

        final_questions = accepted_questions[:question_count]
        if not final_questions:
            raise RuntimeError("No questions passed deterministic and blind verification")

        final_report: dict[str, Any] = {
            "stage": "done",
            "progress": 100,
            "requested": question_count,
            "accepted": len(final_questions),
            "completed_slots": len(final_questions),
            "total_slots": question_count,
            "rounds_run": rounds_run,
            "rejected_by_reason": dict(rejections),
        }

        async with session_scope() as session:
            exam_repo = ExamRepository(session)
            res = await session.execute(
                select(Exam).where(Exam.id == exam_id, Exam.user_id == user_id)
            )
            exam = res.scalar_one_or_none()
            if exam is None:
                return {"status": "not_found"}

            await session.execute(delete(Question).where(Question.exam_id == exam.id))
            for idx, item in enumerate(final_questions, start=1):
                q = Question(
                    exam_id=exam.id,
                    position=idx,
                    type="mcq",
                    prompt=item.prompt,
                    options_json=item.options,
                    answer_key_json={"correct_key": item.correct_key},
                    explanation=item.explanation,
                    difficulty=item.difficulty,
                    topic_id=item.topic_id,
                    marks=marks_per_question,
                    status="active",
                    generator_model=item.generator_model,
                    prompt_version=item.prompt_version,
                    verifier_passed=item.verifier_passed,
                )
                sources = [
                    QuestionSource(
                        document_id=src.document_id,
                        chunk_id=src.chunk_id,
                        document_title_snapshot=src.document_title[:255],
                        page_start=src.page_start,
                        page_end=src.page_end,
                        supporting_quote=item.supporting_quote,
                    )
                    for src in item.sources
                ]
                await exam_repo.add_question_with_sources(question=q, sources=sources)

            exam.status = "draft"
            exam.generation_report_json = final_report

        logger.info(
            "generate_exam_completed",
            exam_id=exam_id_str,
            requested=question_count,
            accepted=len(final_questions),
        )
        return {"status": "draft", "accepted": len(final_questions)}
    except Exception as exc:
        logger.exception("generate_exam_failed", exam_id=exam_id_str, exc_type=type(exc).__name__)
        async with session_scope() as session:
            res = await session.execute(select(Exam).where(Exam.id == exam_id))
            exam = res.scalar_one_or_none()
            if exam is not None:
                exam.status = "failed"
                exam.generation_report_json = {
                    "stage": "failed",
                    "progress": 0,
                    "requested": question_count,
                    "accepted": len(accepted_questions),
                    "completed_slots": len(accepted_questions),
                    "total_slots": question_count,
                    "rejected_by_reason": dict(rejections),
                    "error": str(exc)[:500] or "Exam generation failed",
                }
        raise


async def finalize_overdue_attempts(ctx: dict[str, Any]) -> int:
    """Cron job running every minute to finalize expired in-progress exam attempts."""
    await record_worker_heartbeat(ctx)
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=DEADLINE_GRACE_SECONDS)
    finalized = 0

    async with session_scope() as session:
        repo = AttemptRepository(session)
        overdue_ids = await repo.list_overdue_in_progress_ids(cutoff=cutoff)
        if not overdue_ids:
            return 0

        res = await session.execute(
            select(ExamAttempt)
            .where(ExamAttempt.id.in_(overdue_ids), ExamAttempt.status == "in_progress")
            .options(
                selectinload(ExamAttempt.answers),
                selectinload(ExamAttempt.exam)
                .selectinload(Exam.questions)
                .selectinload(Question.sources),
            )
        )
        for attempt in res.scalars().all():
            if attempt.deadline_at is not None and now > attempt.deadline_at + timedelta(
                seconds=DEADLINE_GRACE_SECONDS
            ):
                score_attempt_deterministic(
                    attempt=attempt,
                    exam=attempt.exam,
                    final_status="expired",
                    finalized_at=attempt.deadline_at,
                )
                finalized += 1

    if finalized > 0:
        logger.info("finalize_overdue_attempts_completed", count=finalized)
    return finalized


async def recompute_user_mastery(
    ctx: dict[str, Any],
    user_id_str: str,
    attempt_id_str: str | None = None,
) -> dict[str, Any]:
    """Background job recomputing topic mastery and recommendations after attempt completion."""
    await record_worker_heartbeat(ctx)
    user_id = uuid.UUID(user_id_str)
    completed_rec_id: uuid.UUID | None = None
    practice_exam_id: uuid.UUID | None = None

    async with session_scope() as session:
        if attempt_id_str:
            attempt_id = uuid.UUID(attempt_id_str)
            att_res = await session.execute(
                select(ExamAttempt)
                .where(ExamAttempt.id == attempt_id, ExamAttempt.user_id == user_id)
                .options(selectinload(ExamAttempt.exam))
            )
            att = att_res.scalar_one_or_none()
            if att is not None:
                rec_raw = att.exam.settings_json.get("recommendation_id")
                if rec_raw:
                    completed_rec_id = uuid.UUID(str(rec_raw))
                    practice_exam_id = att.exam_id

        recs = await sync_recommendations_for_user(
            session,
            user_id=user_id,
            completed_recommendation_id=completed_rec_id,
            practice_exam_id=practice_exam_id,
        )
    return {"recommendations_synced": len(recs)}

from __future__ import annotations

import asyncio
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import fitz
from sqlalchemy import delete, select

from app.api.routes.health import WORKER_HEARTBEAT_KEY
from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import session_scope
from app.models.chunk import Chunk
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.topic import Topic
from app.rag.chunking import chunk_document_pages
from app.rag.embeddings import embed_texts_async, get_embedder
from app.rag.extraction import extract_pdf_pages
from app.rag.normalize import normalize_document_pages
from app.rag.topics import extract_topics_and_assign_chunks
from app.rag.vector_store import PgVectorStore
from app.repositories.document_page_repository import DocumentPageRepository
from app.repositories.processing_job_repository import ProcessingJobRepository
from app.repositories.topic_repository import TopicRepository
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

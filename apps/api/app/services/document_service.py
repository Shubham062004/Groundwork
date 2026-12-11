from __future__ import annotations

import asyncio
import hashlib
import os
import re
import tempfile
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import fitz
from fastapi import UploadFile
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import AppError, BadRequestError, ConflictError, NotFoundError
from app.core.ids import uuid7
from app.core.logging import get_logger
from app.models.document import Document
from app.models.document_page import DocumentPage
from app.models.processing_job import ProcessingJob
from app.repositories.audit_repository import AuditRepository
from app.repositories.document_page_repository import DocumentPageRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.processing_job_repository import ProcessingJobRepository
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusResponse,
    ProcessingJobResponse,
)
from app.storage import Storage, StorageObjectNotFoundError
from app.workers.queue import enqueue_job

logger = get_logger(__name__)

_ALLOWED_MIME_TYPES = frozenset(
    {
        "application/pdf",
        "application/x-pdf",
        "application/octet-stream",
    }
)
_STREAM_CHUNK_BYTES = 64 * 1024
_PDF_MAGIC = b"%PDF-"


def _sanitize_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "document.pdf").name
    cleaned = re.sub(r"[\x00-\x1f\x7f]+", "", base).strip()
    if not cleaned:
        return "document.pdf"
    return cleaned[:255]


def _derive_title(filename: str, custom_title: str | None) -> str:
    if custom_title and custom_title.strip():
        return custom_title.strip()[:255]
    stem = Path(filename).stem
    collapsed = re.sub(r"\s+", " ", stem.replace("_", " ").replace("-", " ")).strip()
    return (collapsed or "Untitled PDF")[:255]


def _inspect_pdf(path: Path, *, max_pages: int) -> int:
    try:
        with fitz.open(str(path)) as pdf:
            if pdf.is_encrypted or pdf.needs_pass:
                raise BadRequestError(
                    code="ENCRYPTED_PDF",
                    message="Password-protected or encrypted PDFs are not supported",
                )
            page_count = int(pdf.page_count)
    except AppError:
        raise
    except Exception as exc:
        raise BadRequestError(
            code="CORRUPT_PDF",
            message="The uploaded file is not a valid readable PDF",
        ) from exc

    if page_count <= 0:
        raise BadRequestError(
            code="EMPTY_PDF",
            message="The PDF contains zero pages",
        )
    if page_count > max_pages:
        raise BadRequestError(
            code="TOO_MANY_PAGES",
            message=f"PDF exceeds the {max_pages}-page limit (found {page_count} pages)",
            details={"page_count": page_count, "max_pages": max_pages},
        )
    return page_count


class DocumentService:
    """Service handling secure PDF ingestion, metadata operations, streaming, and deletion."""

    def __init__(self, session: AsyncSession, settings: Settings, storage: Storage) -> None:
        self.db = session
        self.settings = settings
        self.storage = storage
        self.documents = DocumentRepository(session)
        self.jobs = ProcessingJobRepository(session)
        self.pages = DocumentPageRepository(session)
        self.audits = AuditRepository(session)

    async def upload_pdf(
        self,
        *,
        user_id: uuid.UUID,
        upload: UploadFile,
        title: str | None = None,
    ) -> tuple[Document, ProcessingJob]:
        """Stream, validate, deduplicate, and store an uploaded PDF, then enqueue ingestion."""
        filename = _sanitize_filename(upload.filename)
        if Path(filename).suffix.lower() != ".pdf":
            raise AppError(
                status_code=415,
                code="INVALID_FILE_EXTENSION",
                message="Only .pdf files are supported",
            )

        content_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
        if content_type and content_type not in _ALLOWED_MIME_TYPES:
            raise AppError(
                status_code=415,
                code="INVALID_MIME_TYPE",
                message="File content type must be application/pdf",
                details={"content_type": content_type},
            )

        max_bytes = self.settings.max_upload_mb * 1024 * 1024
        tmp_fd, tmp_name = tempfile.mkstemp(prefix="gw_upload_", suffix=".pdf")
        tmp_path = Path(tmp_name)
        hasher = hashlib.sha256()
        total_bytes = 0
        header_prefix = b""

        try:
            with os.fdopen(tmp_fd, "wb") as handle:
                while True:
                    chunk = await upload.read(_STREAM_CHUNK_BYTES)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise AppError(
                            status_code=413,
                            code="FILE_TOO_LARGE",
                            message=(
                                f"PDF exceeds maximum upload size of {self.settings.max_upload_mb} MB"
                            ),
                            details={"max_upload_mb": self.settings.max_upload_mb},
                        )
                    if len(header_prefix) < len(_PDF_MAGIC):
                        needed = len(_PDF_MAGIC) - len(header_prefix)
                        header_prefix += chunk[:needed]
                    hasher.update(chunk)
                    await asyncio.to_thread(handle.write, chunk)

            if total_bytes == 0 or not header_prefix.startswith(_PDF_MAGIC):
                raise BadRequestError(
                    code="INVALID_PDF_MAGIC",
                    message="Uploaded file does not have a valid %PDF- header",
                )

            page_count = await asyncio.to_thread(
                _inspect_pdf,
                tmp_path,
                max_pages=self.settings.max_pages,
            )
            sha256 = hasher.hexdigest()

            existing = await self.documents.get_active_by_sha256(
                user_id=user_id,
                sha256=sha256,
            )
            if existing is not None:
                raise ConflictError(
                    code="DUPLICATE_DOCUMENT",
                    message="This PDF is already in your library",
                    details={"existing_document_id": str(existing.id)},
                )

            document_id = uuid7()
            storage_key = f"users/{user_id}/documents/{document_id}.pdf"
            await self.storage.put_file(
                storage_key,
                tmp_path,
                content_type="application/pdf",
            )

            try:
                document = await self.documents.create(
                    document_id=document_id,
                    user_id=user_id,
                    title=_derive_title(filename, title),
                    original_filename=filename,
                    storage_key=storage_key,
                    sha256=sha256,
                    size_bytes=total_bytes,
                    page_count=page_count,
                    status="uploaded",
                )
                job = await self.jobs.create(
                    document_id=document.id,
                    kind="ingest",
                    stage="validating",
                    progress=0,
                )
                await self.audits.record(
                    user_id=user_id,
                    event_type="document.uploaded",
                    entity_type="document",
                    entity_id=document.id,
                    metadata_json={"page_count": page_count, "size_bytes": total_bytes},
                )
                await self.db.commit()
                await self.db.refresh(document)
                await self.db.refresh(job)
            except IntegrityError as exc:
                await self.db.rollback()
                await self.storage.delete(storage_key)
                race_existing = await self.documents.get_active_by_sha256(
                    user_id=user_id,
                    sha256=sha256,
                )
                if race_existing is not None:
                    raise ConflictError(
                        code="DUPLICATE_DOCUMENT",
                        message="This PDF is already in your library",
                        details={"existing_document_id": str(race_existing.id)},
                    ) from exc
                raise

            await self._enqueue_ingest(document=document, job=job)
            return document, job
        finally:
            tmp_path.unlink(missing_ok=True)
            await upload.close()

    async def _enqueue_ingest(self, *, document: Document, job: ProcessingJob) -> None:
        try:
            await enqueue_job("process_document", str(document.id), str(job.id))
        except Exception as exc:
            logger.error(
                "enqueue_process_document_failed",
                document_id=str(document.id),
                exc_type=type(exc).__name__,
            )
            document.status = "failed"
            document.error_code = "QUEUE_UNAVAILABLE"
            document.error_message = "Background processing queue is unavailable. Please retry."
            await self.jobs.mark_failed(job, error="Failed to enqueue background job")
            await self.db.commit()
            await self.db.refresh(document)
            await self.db.refresh(job)

    async def list_documents(
        self,
        *,
        user_id: uuid.UUID,
        cursor: str | None = None,
        limit: int = 20,
        status: str | None = None,
    ) -> DocumentListResponse:
        docs, next_cursor, has_more = await self.documents.list_for_user(
            user_id=user_id,
            cursor=cursor,
            limit=limit,
            status=status,
        )
        jobs_map = await self.documents.get_latest_ingest_jobs_map(
            document_ids=[d.id for d in docs]
        )
        items: list[DocumentResponse] = []
        for doc in docs:
            dto = DocumentResponse.model_validate(doc)
            job = jobs_map.get(doc.id)
            dto.latest_job = ProcessingJobResponse.model_validate(job) if job else None
            items.append(dto)
        return DocumentListResponse(items=items, next_cursor=next_cursor, has_more=has_more)

    async def get_document_detail(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> DocumentDetailResponse:
        doc = await self.documents.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise NotFoundError(code="DOCUMENT_NOT_FOUND", message="Document not found")

        jobs = await self.jobs.list_for_document(document_id=document_id, user_id=user_id)
        ingest_jobs = [j for j in jobs if j.kind == "ingest"]
        chunk_count, topic_count = await self.documents.get_counts_for_document(
            document_id=document_id,
            user_id=user_id,
        )
        detail = DocumentDetailResponse.model_validate(doc)
        detail.latest_job = (
            ProcessingJobResponse.model_validate(ingest_jobs[0]) if ingest_jobs else None
        )
        detail.jobs = [ProcessingJobResponse.model_validate(j) for j in jobs]
        detail.chunk_count = chunk_count
        detail.topic_count = topic_count
        return detail

    async def get_document_status(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> DocumentStatusResponse:
        doc = await self.documents.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise NotFoundError(code="DOCUMENT_NOT_FOUND", message="Document not found")
        latest_job = await self.jobs.get_latest_for_document(
            document_id=document_id,
            user_id=user_id,
            kind="ingest",
        )
        return DocumentStatusResponse(
            id=doc.id,
            status=doc.status,
            page_count=doc.page_count,
            ocr_page_count=doc.ocr_page_count,
            ocr_warning=doc.ocr_warning,
            error_code=doc.error_code,
            error_message=doc.error_message,
            latest_job=ProcessingJobResponse.model_validate(latest_job) if latest_job else None,
        )

    async def get_document_for_streaming(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> tuple[Document, AsyncIterator[bytes]]:
        doc = await self.documents.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise NotFoundError(code="DOCUMENT_NOT_FOUND", message="Document not found")
        if not await self.storage.exists(doc.storage_key):
            raise NotFoundError(code="DOCUMENT_FILE_MISSING", message="Document PDF file missing")
        try:
            stream = self.storage.open_stream(doc.storage_key)
        except StorageObjectNotFoundError as exc:
            raise NotFoundError(
                code="DOCUMENT_FILE_MISSING",
                message="Document PDF file missing",
            ) from exc
        return doc, stream

    async def get_document_page(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        page_number: int,
    ) -> DocumentPage:
        doc = await self.documents.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise NotFoundError(code="DOCUMENT_NOT_FOUND", message="Document not found")
        page = await self.pages.get_page_for_user(
            document_id=document_id,
            user_id=user_id,
            page_number=page_number,
        )
        if page is None:
            raise NotFoundError(code="PAGE_NOT_FOUND", message="Document page not found")
        return page

    async def retry_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> DocumentResponse:
        doc = await self.documents.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise NotFoundError(code="DOCUMENT_NOT_FOUND", message="Document not found")
        if doc.status not in {"failed", "uploaded"}:
            raise ConflictError(
                code="DOCUMENT_NOT_RETRYABLE",
                message=f"Cannot retry a document in '{doc.status}' state",
            )

        doc.status = "uploaded"
        doc.error_code = None
        doc.error_message = None
        doc.ocr_warning = None
        job = await self.jobs.create(
            document_id=doc.id,
            kind="ingest",
            stage="validating",
            progress=0,
        )
        await self.db.commit()
        await self.db.refresh(doc)
        await self.db.refresh(job)

        await self._enqueue_ingest(document=doc, job=job)
        response = DocumentResponse.model_validate(doc)
        response.latest_job = ProcessingJobResponse.model_validate(job)
        return response

    async def rename_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str,
    ) -> DocumentResponse:
        doc = await self.documents.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise NotFoundError(code="DOCUMENT_NOT_FOUND", message="Document not found")
        cleaned = " ".join(title.strip().split())
        if not cleaned:
            raise BadRequestError(code="INVALID_TITLE", message="Document title cannot be blank")

        updated = await self.documents.rename(doc, title=cleaned)
        latest_job = await self.jobs.get_latest_for_document(
            document_id=document_id,
            user_id=user_id,
            kind="ingest",
        )
        await self.db.commit()
        await self.db.refresh(updated)
        response = DocumentResponse.model_validate(updated)
        response.latest_job = ProcessingJobResponse.model_validate(latest_job) if latest_job else None
        return response

    async def delete_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        doc = await self.documents.get_by_id_for_user(document_id, user_id)
        if doc is None:
            raise NotFoundError(code="DOCUMENT_NOT_FOUND", message="Document not found")

        storage_key = doc.storage_key
        await self.documents.mark_deleted(doc, datetime.now(UTC))
        await self.audits.record(
            user_id=user_id,
            event_type="document.deleted",
            entity_type="document",
            entity_id=document_id,
        )
        await self.db.commit()

        try:
            await enqueue_job(
                "delete_document_assets",
                str(document_id),
                str(user_id),
                storage_key,
            )
        except Exception as exc:
            logger.error(
                "enqueue_delete_document_assets_failed",
                document_id=str(document_id),
                exc_type=type(exc).__name__,
            )

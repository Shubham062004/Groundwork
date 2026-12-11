from __future__ import annotations

import uuid
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import get_current_user, get_db, require_csrf
from app.core.rate_limit import UPLOAD_RATE_LIMIT, rate_limit_by_user
from app.models.user import User
from app.schemas.document import (
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentPageResponse,
    DocumentRenameRequest,
    DocumentResponse,
    DocumentStatusResponse,
    ProcessingJobResponse,
)
from app.services.document_service import DocumentService
from app.storage import get_storage

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(require_csrf),
        Depends(rate_limit_by_user(UPLOAD_RATE_LIMIT)),
    ],
)
async def upload_document(
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentResponse:
    """Upload, validate, and store a study PDF for background ingestion."""
    storage = get_storage(settings)
    service = DocumentService(db, settings, storage)
    document, job = await service.upload_pdf(user_id=user.id, upload=file, title=title)
    payload = DocumentResponse.model_validate(document)
    payload.latest_job = ProcessingJobResponse.model_validate(job)
    return payload


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    doc_status: str | None = Query(default=None, alias="status"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentListResponse:
    """List documents owned by the authenticated user with cursor pagination."""
    service = DocumentService(db, settings, get_storage(settings))
    return await service.list_documents(
        user_id=user.id,
        cursor=cursor,
        limit=limit,
        status=doc_status,
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentDetailResponse:
    """Get metadata, counts, and processing history for a single owned document."""
    service = DocumentService(db, settings, get_storage(settings))
    return await service.get_document_detail(document_id=document_id, user_id=user.id)


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
async def get_document_status(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentStatusResponse:
    """Return lightweight status and latest processing job progress for polling."""
    service = DocumentService(db, settings, get_storage(settings))
    return await service.get_document_status(document_id=document_id, user_id=user.id)


@router.get("/{document_id}/file")
async def stream_document_file(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StreamingResponse:
    """Stream the original PDF inline for the document owner only."""
    service = DocumentService(db, settings, get_storage(settings))
    doc, stream = await service.get_document_for_streaming(
        document_id=document_id,
        user_id=user.id,
    )
    encoded_name = quote(doc.original_filename)
    headers = {
        "Content-Disposition": f"inline; filename*=UTF-8''{encoded_name}",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=3600",
    }
    return StreamingResponse(stream, media_type="application/pdf", headers=headers)


@router.get("/{document_id}/pages/{page_number}", response_model=DocumentPageResponse)
async def get_document_page(
    document_id: uuid.UUID,
    page_number: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentPageResponse:
    """Return extracted/OCR text and metadata for a single page of an owned document."""
    service = DocumentService(db, settings, get_storage(settings))
    page = await service.get_document_page(
        document_id=document_id,
        user_id=user.id,
        page_number=page_number,
    )
    return DocumentPageResponse.model_validate(page)


@router.post(
    "/{document_id}/retry",
    response_model=DocumentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_csrf)],
)
async def retry_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentResponse:
    """Re-enqueue background ingestion for a failed document."""
    service = DocumentService(db, settings, get_storage(settings))
    return await service.retry_document(document_id=document_id, user_id=user.id)


@router.patch(
    "/{document_id}",
    response_model=DocumentResponse,
    dependencies=[Depends(require_csrf)],
)
async def rename_document(
    document_id: uuid.UUID,
    payload: DocumentRenameRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentResponse:
    """Update a document's display title."""
    service = DocumentService(db, settings, get_storage(settings))
    return await service.rename_document(
        document_id=document_id,
        user_id=user.id,
        title=payload.title,
    )


@router.delete(
    "/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
async def delete_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> None:
    """Soft-delete a document immediately and enqueue hard deletion of chunks, pages, topics, and file."""
    service = DocumentService(db, settings, get_storage(settings))
    await service.delete_document(document_id=document_id, user_id=user.id)

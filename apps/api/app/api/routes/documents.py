from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.deps import get_current_user, get_db, require_csrf
from app.core.rate_limit import UPLOAD_RATE_LIMIT, rate_limit_by_user
from app.models.user import User
from app.schemas.document import DocumentResponse, ProcessingJobResponse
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

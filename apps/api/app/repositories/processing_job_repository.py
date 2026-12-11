from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.models.processing_job import ProcessingJob
from app.repositories.base import BaseRepository


class ProcessingJobRepository(BaseRepository[ProcessingJob]):
    """Data access layer for document ingestion and deletion jobs."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create(
        self,
        *,
        document_id: uuid.UUID,
        kind: str = "ingest",
        stage: str = "validating",
        progress: int = 0,
    ) -> ProcessingJob:
        job = ProcessingJob(
            document_id=document_id,
            kind=kind,
            status="queued",
            stage=stage,
            progress=progress,
            attempts=0,
        )
        self.session.add(job)
        await self.session.flush()
        return job

    async def get_by_id(self, job_id: uuid.UUID) -> ProcessingJob | None:
        result = await self.session.execute(
            select(ProcessingJob).where(ProcessingJob.id == job_id)
        )
        return result.scalar_one_or_none()

    async def get_latest_for_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        kind: str = "ingest",
    ) -> ProcessingJob | None:
        result = await self.session.execute(
            select(ProcessingJob)
            .join(Document, ProcessingJob.document_id == Document.id)
            .where(
                ProcessingJob.document_id == document_id,
                ProcessingJob.kind == kind,
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
            )
            .order_by(ProcessingJob.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_for_document(
        self,
        *,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> list[ProcessingJob]:
        result = await self.session.execute(
            select(ProcessingJob)
            .join(Document, ProcessingJob.document_id == Document.id)
            .where(
                ProcessingJob.document_id == document_id,
                Document.user_id == user_id,
            )
            .order_by(ProcessingJob.created_at.desc())
        )
        return list(result.scalars().all())

    async def mark_running(self, job: ProcessingJob) -> None:
        job.status = "running"
        job.attempts = job.attempts + 1
        job.started_at = datetime.now(UTC)
        job.error = None
        await self.session.flush()

    async def update_stage(
        self,
        job: ProcessingJob,
        *,
        stage: str,
        progress: int,
        metrics_json: dict[str, Any] | None = None,
    ) -> None:
        job.stage = stage
        job.progress = max(0, min(100, progress))
        if metrics_json is not None:
            job.metrics_json = metrics_json
        await self.session.flush()

    async def mark_completed(
        self,
        job: ProcessingJob,
        *,
        metrics_json: dict[str, Any] | None = None,
    ) -> None:
        job.status = "completed"
        job.stage = "done"
        job.progress = 100
        job.finished_at = datetime.now(UTC)
        if metrics_json is not None:
            job.metrics_json = metrics_json
        await self.session.flush()

    async def mark_failed(
        self,
        job: ProcessingJob,
        *,
        error: str,
        metrics_json: dict[str, Any] | None = None,
    ) -> None:
        job.status = "failed"
        job.finished_at = datetime.now(UTC)
        job.error = error
        if metrics_json is not None:
            job.metrics_json = metrics_json
        await self.session.flush()

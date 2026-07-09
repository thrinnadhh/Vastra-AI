"""FastAPI route handlers for Virtual Try-On endpoints."""

from __future__ import annotations

import contextlib
import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session, get_settings, get_storage
from app.api.schemas.tryon import TryOnJobRequest, TryOnJobResponse
from app.core.config import Settings
from app.core.errors import AppError
from app.core.security import verify_api_key
from app.jobs.queue import TryOnJobQueue
from app.models.database import TryOnJobTable
from app.models.domain import TryOnJobStatus
from app.storage.object_storage import ObjectStorage
from app.tryon.provider import CATEGORY_MAPPING

router = APIRouter(
    prefix="/virtual-tryon",
    tags=["virtual-tryon"],
    dependencies=[Depends(verify_api_key)],
)


def _to_response(job: TryOnJobTable, result_url: str | None = None) -> TryOnJobResponse:
    """Map TryOnJobTable database model to TryOnJobResponse schema."""
    return TryOnJobResponse(
        job_id=job.id,
        status=job.status,
        customer_image_key=job.customer_image_key,
        garment_image_key=job.garment_image_key,
        category=job.category,
        result_url=result_url,
        expires_at=job.expires_at,
        model_version=job.model_version,
        provider=job.provider,
        inference_duration=job.inference_duration,
        quality_score=job.quality_score,
        warnings=job.warnings,
        error_code=job.error_code,
        error_message=job.error_message,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )


@router.post("/jobs", response_model=TryOnJobResponse, status_code=201)
async def create_tryon_job(
    request: Request,
    payload: TryOnJobRequest,
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> TryOnJobResponse:
    """Submit a new Virtual Try-On job, or return a cached result if identical request exists."""
    # 1. Verify that both inputs exist in private storage
    if not await storage.exists(payload.customer_image_key) or not await storage.exists(
        payload.garment_image_key
    ):
        raise AppError(
            code="INPUT_IMAGE_NOT_FOUND",
            message="One or both input images could not be found in storage.",
            status_code=400,
        )

    # 2. Retrieve bytes to compute content hashes
    try:
        cust_bytes = await storage.get_object(payload.customer_image_key)
        garm_bytes = await storage.get_object(payload.garment_image_key)
    except Exception as e:
        raise AppError(
            code="STORAGE_READ_ERROR",
            message=f"Failed to read input images from storage: {str(e)}",
            status_code=500,
        ) from e

    customer_hash = hashlib.sha256(cust_bytes).hexdigest()
    garment_hash = hashlib.sha256(garm_bytes).hexdigest()

    category_mapped = CATEGORY_MAPPING.get(payload.category)
    if not category_mapped:
        raise AppError(
            code="INVALID_CATEGORY",
            message="Unsupported garment category for try-on.",
            status_code=400,
        )

    # 3. Calculate content-based cache key
    model_version = "fashn-vton-v1.5"
    preprocessing_version = "v1"
    content_hash = hashlib.sha256(
        f"{customer_hash}:{garment_hash}:{category_mapped}:{model_version}:{preprocessing_version}".encode()
    ).hexdigest()

    # 4. Check for active or completed cache hits
    stmt = select(TryOnJobTable).where(TryOnJobTable.content_hash == content_hash)
    res = await session.execute(stmt)
    existing_job = res.scalar_one_or_none()

    if existing_job:
        if existing_job.status == TryOnJobStatus.COMPLETED and existing_job.result_image_key:
            # Cache hit: generate fresh signed URL
            with contextlib.suppress(Exception):
                result_url = await storage.generate_signed_url(existing_job.result_image_key)
                return _to_response(existing_job, result_url)
        elif existing_job.status in {
            TryOnJobStatus.QUEUED,
            TryOnJobStatus.VALIDATING,
            TryOnJobStatus.PREPROCESSING,
            TryOnJobStatus.GENERATING,
            TryOnJobStatus.POSTPROCESSING,
        }:
            # Active job duplicate: return existing job status
            return _to_response(existing_job)

    # 5. Create new job record
    job_id = f"tryon-{uuid.uuid4().hex[:12]}"
    now = datetime.now(UTC)

    new_job = TryOnJobTable(
        id=job_id,
        status=TryOnJobStatus.QUEUED,
        customer_image_key=payload.customer_image_key,
        garment_image_key=payload.garment_image_key,
        customer_image_hash=customer_hash,
        garment_image_hash=garment_hash,
        category=category_mapped,
        content_hash=content_hash,
        created_at=now,
        updated_at=now,
    )

    session.add(new_job)
    await session.commit()

    # 6. Enqueue background task
    session_factory: Any = request.app.state.session_factory
    await TryOnJobQueue.enqueue(job_id, session_factory, storage, settings)

    return _to_response(new_job)


@router.get("/jobs/{job_id}", response_model=TryOnJobResponse)
async def get_tryon_job(
    job_id: str,
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(get_storage),
) -> TryOnJobResponse:
    """Retrieve try-on job status and results."""
    stmt = select(TryOnJobTable).where(TryOnJobTable.id == job_id)
    res = await session.execute(stmt)
    job = res.scalar_one_or_none()

    if not job:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Virtual try-on job with ID '{job_id}' not found.",
            status_code=404,
        )

    result_url = None
    if job.status == TryOnJobStatus.COMPLETED and job.result_image_key:
        with contextlib.suppress(Exception):
            result_url = await storage.generate_signed_url(job.result_image_key)

    return _to_response(job, result_url)


@router.delete("/jobs/{job_id}", response_model=TryOnJobResponse)
async def cancel_tryon_job(
    job_id: str,
    session: AsyncSession = Depends(get_db_session),
    storage: ObjectStorage = Depends(get_storage),
) -> TryOnJobResponse:
    """Cancel an active try-on job or delete a completed one."""
    stmt = select(TryOnJobTable).where(TryOnJobTable.id == job_id)
    res = await session.execute(stmt)
    job = res.scalar_one_or_none()

    if not job:
        raise AppError(
            code="JOB_NOT_FOUND",
            message=f"Virtual try-on job with ID '{job_id}' not found.",
            status_code=404,
        )

    if job.status in {
        TryOnJobStatus.QUEUED,
        TryOnJobStatus.VALIDATING,
        TryOnJobStatus.PREPROCESSING,
        TryOnJobStatus.GENERATING,
        TryOnJobStatus.POSTPROCESSING,
    }:
        # Cancel running task
        await TryOnJobQueue.cancel(job_id)
        job.status = TryOnJobStatus.CANCELLED
        job.error_code = "JOB_CANCELLED"
        job.error_message = "The virtual try-on job was cancelled."
        job.updated_at = datetime.now(UTC)
        await session.commit()

    return _to_response(job)

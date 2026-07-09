"""Asynchronous task execution for Virtual Try-On jobs."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.models.database import TryOnJobTable
from app.models.domain import TryOnJobStatus
from app.storage.object_storage import ObjectStorage
from app.tryon.provider import SelfHostedVirtualTryOnProvider, TryOnRequest


async def run_tryon_job_async(
    job_id: str,
    session_factory: async_sessionmaker[AsyncSession],
    storage: ObjectStorage,
    settings: Settings,
) -> None:
    """Async background task that executes the try-on pipeline and updates DB states."""
    provider = SelfHostedVirtualTryOnProvider(mock_mode=True)

    async def update_status(
        status: TryOnJobStatus,
        result_key: str | None = None,
        error_code: str | None = None,
        error_msg: str | None = None,
        duration: float | None = None,
        quality: float | None = None,
        warnings: list[str] | None = None,
    ) -> None:
        async with session_factory() as session:
            stmt = select(TryOnJobTable).where(TryOnJobTable.id == job_id)
            res = await session.execute(stmt)
            job = res.scalar_one_or_none()
            if job:
                job.status = status
                job.updated_at = datetime.now(UTC)
                if result_key:
                    job.result_image_key = result_key
                    job.expires_at = datetime.now(UTC) + timedelta(
                        seconds=settings.signed_url_expiry_seconds
                    )
                if error_code:
                    job.error_code = error_code
                    job.error_message = error_msg
                if duration is not None:
                    job.inference_duration = duration
                if quality is not None:
                    job.quality_score = quality
                if warnings is not None:
                    job.warnings = warnings
                await session.commit()

    try:
        # 1. Transition to VALIDATING
        await update_status(TryOnJobStatus.VALIDATING)

        async with session_factory() as session:
            stmt = select(TryOnJobTable).where(TryOnJobTable.id == job_id)
            res = await session.execute(stmt)
            job = res.scalar_one_or_none()
            if not job:
                return
            cust_key = job.customer_image_key
            garm_key = job.garment_image_key
            category = job.category

        # Verify input images exist
        if not await storage.exists(cust_key) or not await storage.exists(garm_key):
            await update_status(
                TryOnJobStatus.FAILED,
                error_code="INPUT_IMAGE_NOT_FOUND",
                error_msg="One or both input images could not be found in storage.",
            )
            return

        # 2. Transition to PREPROCESSING
        await update_status(TryOnJobStatus.PREPROCESSING)
        cust_bytes = await storage.get_object(cust_key)
        garm_bytes = await storage.get_object(garm_key)

        # 3. Transition to GENERATING
        await update_status(TryOnJobStatus.GENERATING)

        # Build try-on request
        try_request = TryOnRequest(
            customer_image_bytes=cust_bytes,
            garment_image_bytes=garm_bytes,
            category=cast(Literal["TOP", "BOTTOM", "ONE_PIECE"], category),
            product_id="dummy-prod",
            variant_id="dummy-var",
        )

        # Simulate timeout support (e.g. 30 seconds max)
        async with asyncio.timeout(30.0):
            result = await provider.generate(try_request)

        # 4. Transition to POSTPROCESSING
        await update_status(TryOnJobStatus.POSTPROCESSING)

        # Store output still-image in private storage
        result_key = f"tryon_results/{job_id}.jpg"
        await storage.put_object(
            result_key, result.generated_image_bytes, content_type="image/jpeg"
        )

        # 5. Transition to COMPLETED
        await update_status(
            TryOnJobStatus.COMPLETED,
            result_key=result_key,
            duration=float(result.latency_ms) / 1000.0,
            quality=result.quality_score,
            warnings=result.warnings,
        )

    except asyncio.CancelledError:
        # Handle cancellation
        await update_status(
            TryOnJobStatus.CANCELLED,
            error_code="JOB_CANCELLED",
            error_msg="The virtual try-on job was cancelled.",
        )
        raise
    except TimeoutError:
        await update_status(
            TryOnJobStatus.FAILED,
            error_code="GENERATION_TIMEOUT",
            error_msg="The virtual try-on job timed out during generation.",
        )
    except Exception as e:
        await update_status(
            TryOnJobStatus.FAILED,
            error_code="PIPELINE_ERROR",
            error_msg=f"An error occurred in the try-on pipeline: {str(e)}",
        )


def run_tryon_job_sync(job_id: str) -> None:
    """Sync entrypoint for external workers (e.g. RQ worker thread)."""
    settings = Settings()
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.storage.database import create_session_factory
    from app.storage.object_storage import LocalObjectStorage

    engine = create_async_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    storage = LocalObjectStorage(base_path=Path(settings.storage_local_path))

    asyncio.run(run_tryon_job_async(job_id, session_factory, storage, settings))

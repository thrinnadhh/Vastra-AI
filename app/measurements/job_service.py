"""In-memory asynchronous body measurement job service for the Sprint 5 PoC."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from app.api.schemas.body_measurements import (
    MeasurementJobErrorSchema,
    MeasurementJobResponse,
    MeasurementJobStatus,
    MeasurementResultSchema,
)
from app.core.errors import AppError
from app.measurements.estimator import (
    DISCLAIMER,
    BodyMeasurementEstimator,
    GeometricBodyMeasurementEstimator,
    ImageInput,
    MeasurementResult,
)


@dataclass
class MeasurementJobRecord:
    """Mutable in-memory record for a PoC measurement job."""

    job_id: str
    status: MeasurementJobStatus
    created_at: datetime
    updated_at: datetime
    result: MeasurementResult | None = None
    error: MeasurementJobErrorSchema | None = None
    task: asyncio.Task[None] | None = None


class MeasurementJobService:
    """Create and manage asynchronous still-image measurement jobs."""

    def __init__(self, estimator: BodyMeasurementEstimator | None = None) -> None:
        self.estimator = estimator or GeometricBodyMeasurementEstimator()
        self._jobs: dict[str, MeasurementJobRecord] = {}
        self._lock = asyncio.Lock()

    async def create_job(
        self,
        *,
        front_image: ImageInput,
        side_image: ImageInput,
        verified_height_cm: float,
    ) -> MeasurementJobResponse:
        job_id = f"meas-{uuid.uuid4().hex[:12]}"
        now = datetime.now(UTC)
        record = MeasurementJobRecord(
            job_id=job_id,
            status=MeasurementJobStatus.PENDING,
            created_at=now,
            updated_at=now,
        )
        async with self._lock:
            self._jobs[job_id] = record
        record.task = asyncio.create_task(
            self._run_job(
                record=record,
                front_image=front_image,
                side_image=side_image,
                verified_height_cm=verified_height_cm,
            )
        )
        return self._response(record)

    async def get_job(self, job_id: str) -> MeasurementJobResponse | None:
        async with self._lock:
            record = self._jobs.get(job_id)
        return self._response(record) if record else None

    async def cancel_job(self, job_id: str) -> MeasurementJobResponse | None:
        async with self._lock:
            record = self._jobs.get(job_id)
            if record is None:
                return None
            if record.status in {MeasurementJobStatus.PENDING, MeasurementJobStatus.RUNNING}:
                if record.task and not record.task.done():
                    record.task.cancel()
                record.status = MeasurementJobStatus.CANCELLED
                record.updated_at = datetime.now(UTC)
                record.error = MeasurementJobErrorSchema(
                    code="JOB_CANCELLED",
                    message="Measurement job was cancelled.",
                )
        return self._response(record)

    async def _run_job(
        self,
        *,
        record: MeasurementJobRecord,
        front_image: ImageInput,
        side_image: ImageInput,
        verified_height_cm: float,
    ) -> None:
        try:
            await self._set_running(record)
            result = await self.estimator.estimate(front_image, side_image, verified_height_cm)
            async with self._lock:
                if record.status == MeasurementJobStatus.CANCELLED:
                    return
                record.status = MeasurementJobStatus.SUCCESS
                record.result = result
                record.updated_at = datetime.now(UTC)
        except asyncio.CancelledError:
            async with self._lock:
                record.status = MeasurementJobStatus.CANCELLED
                record.updated_at = datetime.now(UTC)
                record.error = MeasurementJobErrorSchema(
                    code="JOB_CANCELLED",
                    message="Measurement job was cancelled.",
                )
        except AppError as exc:
            async with self._lock:
                record.status = MeasurementJobStatus.FAILED
                record.updated_at = datetime.now(UTC)
                record.error = MeasurementJobErrorSchema(code=exc.code, message=exc.message)
        except Exception:
            async with self._lock:
                record.status = MeasurementJobStatus.FAILED
                record.updated_at = datetime.now(UTC)
                record.error = MeasurementJobErrorSchema(
                    code="MEASUREMENT_ESTIMATION_FAILED",
                    message="Measurement estimation failed.",
                )

    async def _set_running(self, record: MeasurementJobRecord) -> None:
        async with self._lock:
            if record.status == MeasurementJobStatus.CANCELLED:
                return
            record.status = MeasurementJobStatus.RUNNING
            record.updated_at = datetime.now(UTC)

    def _response(self, record: MeasurementJobRecord) -> MeasurementJobResponse:
        result = None
        if record.result is not None:
            result = MeasurementResultSchema.model_validate(
                {
                    "measurements": {
                        name: {
                            "value": estimate.value,
                            "confidence": estimate.confidence,
                            "lowerBound": estimate.lower_bound,
                            "upperBound": estimate.upper_bound,
                            "source": estimate.source,
                            "modelVersion": estimate.model_version,
                        }
                        for name, estimate in record.result.measurements.items()
                    },
                    "quality": record.result.quality,
                    "failureRate": record.result.failure_rate,
                    "warnings": record.result.warnings,
                    "disclaimer": record.result.disclaimer,
                    "modelVersion": record.result.model_version,
                }
            )
        return MeasurementJobResponse(
            job_id=record.job_id,
            status=record.status,
            created_at=record.created_at,
            updated_at=record.updated_at,
            result=result,
            error=record.error,
            disclaimer=DISCLAIMER,
        )


measurement_job_service = MeasurementJobService()

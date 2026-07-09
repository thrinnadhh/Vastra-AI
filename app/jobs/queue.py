"""Queue management for Virtual Try-On jobs."""

from __future__ import annotations

import asyncio
from typing import Any

from app.core.config import Settings
from app.jobs.tasks import run_tryon_job_async
from app.storage.object_storage import ObjectStorage


class TryOnJobQueue:
    """Manages enqueueing and cancellation of virtual try-on jobs."""

    _active_tasks: dict[str, asyncio.Task[Any]] = {}
    _lock = asyncio.Lock()

    @classmethod
    async def enqueue(
        cls,
        job_id: str,
        session_factory: Any,
        storage: ObjectStorage,
        settings: Settings,
    ) -> None:
        """Enqueue a try-on job for execution."""
        if settings.environment == "test":
            # Direct in-memory async task runner for isolated testing
            async with cls._lock:
                task = asyncio.create_task(
                    run_tryon_job_async(job_id, session_factory, storage, settings)
                )
                cls._active_tasks[job_id] = task
            return

        # In production/development, we use RQ or fall back
        try:
            # RQ is synchronous-client based, so we wrap it or use a sync connection
            import redis
            from rq import Queue

            sync_conn = redis.from_url(settings.redis_url)
            q = Queue("tryon", connection=sync_conn)
            # We enqueue the runner task
            from app.jobs.tasks import run_tryon_job_sync

            q.enqueue(run_tryon_job_sync, job_id, job_id=job_id)
        except Exception:
            # Fallback to async in-memory task runner if Redis/RQ is not fully configured
            async with cls._lock:
                task = asyncio.create_task(
                    run_tryon_job_async(job_id, session_factory, storage, settings)
                )
                cls._active_tasks[job_id] = task

    @classmethod
    async def cancel(cls, job_id: str) -> bool:
        """Cancel an active in-memory try-on job."""
        async with cls._lock:
            task = cls._active_tasks.pop(job_id, None)
            if task and not task.done():
                task.cancel()
                return True
        return False

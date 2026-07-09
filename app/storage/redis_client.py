"""Redis client and health check."""

from __future__ import annotations

import redis.asyncio as aioredis

from app.core.config import Settings


def create_redis_client(settings: Settings) -> aioredis.Redis[str]:
    """Create async Redis client."""
    return aioredis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=settings.redis_health_check_timeout,
    )


async def check_redis_connection(client: aioredis.Redis[str]) -> bool:
    """Verify Redis connectivity."""
    result = await client.ping()
    return result is True

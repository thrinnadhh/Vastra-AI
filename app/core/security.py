"""API key authentication for backend integration."""

from __future__ import annotations

from fastapi import Header, Request

from app.core.config import Settings
from app.core.errors import UnauthorizedError


async def verify_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> str:
    """Validate service-to-service API key."""
    settings: Settings = request.app.state.settings

    if not x_api_key or x_api_key != settings.api_key:
        raise UnauthorizedError()

    return x_api_key

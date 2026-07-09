"""Standard error types and HTTP error envelope."""

from __future__ import annotations

from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorDetail(BaseModel):
    """Standard API error envelope."""

    code: str
    message: str
    trace_id: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail


class AppError(Exception):
    """Application-level error with HTTP mapping."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Invalid or missing API key") -> None:
        super().__init__(code="UNAUTHORIZED", message=message, status_code=401)


class ServiceUnavailableError(AppError):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(
            code=code,
            message=message,
            status_code=503,
            details=details,
        )


def get_trace_id(request: Request) -> str:
    """Extract or generate a trace ID for the request."""
    trace_id = request.headers.get("X-Trace-Id") or request.headers.get("X-Request-Id")
    if trace_id:
        return trace_id
    return request.state.trace_id if hasattr(request.state, "trace_id") else "unknown"


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Handle AppError exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=ErrorDetail(
                code=exc.code,
                message=exc.message,
                trace_id=get_trace_id(request),
                details=exc.details,
            )
        ).model_dump(),
    )


async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle unexpected exceptions without exposing stack traces."""
    from app.core.logging import get_logger

    logger = get_logger(__name__)
    logger.exception("unhandled_exception", exc_type=type(exc).__name__)

    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            error=ErrorDetail(
                code="INTERNAL_ERROR",
                message="An unexpected error occurred.",
                trace_id=get_trace_id(request),
            )
        ).model_dump(),
    )

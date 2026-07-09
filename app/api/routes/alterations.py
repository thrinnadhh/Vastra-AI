"""FastAPI route handlers for alteration estimates."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, status

from app.alterations.recommendation_engine import AlterationRecommendationEngine
from app.api.schemas.alterations import (
    AlterationEstimateRequest,
    AlterationEstimateResponse,
)
from app.core.security import verify_api_key

router = APIRouter(
    prefix="/alterations",
    tags=["alterations"],
    dependencies=[Depends(verify_api_key)],
)

engine = AlterationRecommendationEngine()


@router.post(
    "/estimate",
    response_model=AlterationEstimateResponse,
    status_code=status.HTTP_200_OK,
    summary="Estimate garment alteration operations with deterministic rules",
)
async def estimate_alterations(payload: AlterationEstimateRequest) -> dict[str, Any]:
    """Estimate alteration operations for a selected base variant."""
    return engine.estimate(payload)

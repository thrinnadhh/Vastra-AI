"""FastAPI route handlers for Garment Measurement endpoints."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_db_session
from app.api.schemas.garment_measurements import (
    BulkImportResponse,
    CreateGarmentVersionRequest,
    CreateProductMeasurementsRequest,
    VariantMeasurementResponse,
)
from app.core.errors import AppError
from app.core.security import verify_api_key
from app.fit.garment_service import GarmentMeasurementService

router = APIRouter(
    prefix="/products",
    tags=["garment-measurements"],
    dependencies=[Depends(verify_api_key)],
)

service = GarmentMeasurementService()


@router.post(
    "/{product_id}/measurements",
    response_model=list[VariantMeasurementResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create or update garment measurements for a product's size variants",
)
async def create_product_measurements(
    product_id: str,
    payload: CreateProductMeasurementsRequest,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    # Convert variants schemas to raw dict lists
    variants_list = []
    for var in payload.variants:
        v_dict = var.model_dump()
        variants_list.append(v_dict)

    prod = await service.create_or_update_product_measurements(
        session=session,
        product_id=product_id,
        category=payload.category,
        variants_data=variants_list,
    )

    # Return serialized latest versions for each variant
    output = []
    for v in prod.variants:
        latest_v = max(v.measurement_versions, key=lambda version: version.version)
        output.append(service._serialize_variant_version(v, latest_v, prod.category))
    return output


@router.get(
    "/{product_id}/measurements",
    response_model=list[VariantMeasurementResponse],
    summary="Get the latest measurements for all variants of a product",
)
async def get_product_measurements(
    product_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> list[dict[str, Any]]:
    return await service.get_latest_measurements_for_product(session, product_id)


@router.get(
    "/{product_id}/variants/{variant_id}/measurements",
    response_model=VariantMeasurementResponse,
    summary="Get latest measurements for a specific variant of a product",
)
async def get_variant_measurements(
    product_id: str,
    variant_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    return await service.get_latest_variant_measurements(session, product_id, variant_id)


@router.post(
    "/{product_id}/variants/{variant_id}/measurements/versions",
    response_model=VariantMeasurementResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Append a new version of measurements to a specific variant",
)
async def create_variant_version(
    product_id: str,
    variant_id: str,
    payload: CreateGarmentVersionRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    v_dict = payload.model_dump()
    return await service.create_new_variant_version(session, product_id, variant_id, v_dict)


@router.post(
    "/measurements/import",
    response_model=BulkImportResponse,
    status_code=status.HTTP_200_OK,
    summary="Bulk import garment measurements from CSV or Excel file",
)
async def import_measurements(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db_session),
) -> dict[str, Any]:
    filename = str(file.filename).lower()
    if filename.endswith(".csv"):
        file_type: Literal["csv", "excel"] = "csv"
    elif filename.endswith(".xlsx"):
        file_type = "excel"
    else:
        raise AppError(
            code="UNSUPPORTED_FILE_TYPE",
            message="Only CSV (.csv) and Excel (.xlsx) files are supported for import.",
            status_code=400,
        )

    content = await file.read()
    return await service.bulk_import_measurements(session, content, file_type)

"""Service layer for Garment Measurement business logic and imports."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import AppError
from app.fit.importer import parse_csv, parse_excel, process_import_data
from app.models.database import (
    AlterationLimitTable,
    GarmentMeasurementTable,
    GarmentMeasurementVersion,
    MeasurementImportError,
    MeasurementImportJob,
    Product,
    ProductVariant,
)
from app.models.domain import FabricStretchType, FitPreferenceType, GarmentCategory
from app.validation.garment_rules import check_missing_measurements, validate_row_fields


class GarmentMeasurementService:
    """Orchestrates garment measurements, versions, bulk imports, and quality checks."""

    def _string_value(self, value: Any) -> str | None:
        """Normalize enum/string payload values before validation and persistence."""
        if value is None:
            return None
        enum_value = getattr(value, "value", None)
        normalized = str(enum_value if enum_value is not None else value).strip()
        return normalized or None

    def _resolve_verification_status(self, value: Any, source: str) -> str:
        """Use an explicit verification status, or infer one from measurement source."""
        explicit = self._string_value(value)
        if explicit:
            return explicit

        normalized_source = source.upper()
        if "TAILOR" in normalized_source:
            return "TAILOR_VERIFIED"
        if "QA" in normalized_source or "VERIFIED" in normalized_source:
            return "VERIFIED"
        if "MERCHANT" in normalized_source:
            return "MERCHANT_REPORTED"
        if "USER" in normalized_source:
            return "USER_REPORTED"
        return "PENDING"

    def _validate_measurement_payload(
        self,
        *,
        product_id: str,
        category: GarmentCategory,
        variant_id: str,
        label_size: str,
        fit_type: str,
        fabric_stretch: str,
        measurements: dict[str, Any],
    ) -> None:
        """Apply the same hard measurement checks used by bulk imports."""
        row = {
            "productId": product_id,
            "variantId": variant_id,
            "labelSize": label_size,
            "category": category.value,
            "fitType": fit_type,
            "fabricStretch": fabric_stretch,
            **measurements,
        }
        errors = validate_row_fields(row)
        missing = check_missing_measurements(row)
        if errors or missing:
            messages = [*errors.values(), *missing]
            raise AppError(
                code="INVALID_GARMENT_MEASUREMENTS",
                message="; ".join(messages),
                status_code=400,
                details={"variantId": variant_id, "fields": errors, "missing": missing},
            )

    async def get_product_by_id(self, session: AsyncSession, product_id: str) -> Product | None:
        """Fetch product by its unique product_id with eager loaded variants."""
        stmt = (
            select(Product)
            .where(Product.product_id == product_id)
            .options(
                selectinload(Product.variants)
                .selectinload(ProductVariant.measurement_versions)
                .selectinload(GarmentMeasurementVersion.measurements),
                selectinload(Product.variants)
                .selectinload(ProductVariant.measurement_versions)
                .selectinload(GarmentMeasurementVersion.alteration_limits),
            )
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_variant_by_id(
        self, session: AsyncSession, product_id: str, variant_id: str
    ) -> ProductVariant | None:
        """Fetch variant by product_id and variant_id."""
        # First ensure product exists
        prod = await self.get_product_by_id(session, product_id)
        if not prod:
            return None
        stmt = (
            select(ProductVariant)
            .where(
                ProductVariant.product_id == prod.id,
                ProductVariant.variant_id == variant_id,
            )
            .options(
                selectinload(ProductVariant.measurement_versions).selectinload(
                    GarmentMeasurementVersion.measurements
                ),
                selectinload(ProductVariant.measurement_versions).selectinload(
                    GarmentMeasurementVersion.alteration_limits
                ),
            )
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_or_update_product_measurements(
        self,
        session: AsyncSession,
        product_id: str,
        category: GarmentCategory,
        variants_data: list[dict[str, Any]],
        source: str = "MERCHANT_INGEST",
    ) -> Product:
        """Create or update a product and its variants' measurements."""
        normalized_variants: list[dict[str, Any]] = []
        for v_data in variants_data:
            variant_id = self._string_value(v_data.get("variantId") or v_data.get("variant_id"))
            label_size = self._string_value(v_data.get("labelSize") or v_data.get("label_size"))
            fit_val = self._string_value(v_data.get("fitType") or v_data.get("fit_type"))
            stretch_val = self._string_value(
                v_data.get("fabricStretch") or v_data.get("fabric_stretch")
            )
            if not all((variant_id, label_size, fit_val, stretch_val)):
                raise AppError(
                    code="INVALID_VARIANT",
                    message="variantId, labelSize, fitType, and fabricStretch are required.",
                    status_code=400,
                )
            assert variant_id is not None
            assert label_size is not None
            assert fit_val is not None
            assert stretch_val is not None

            m = v_data.get("measurements") or {}
            self._validate_measurement_payload(
                product_id=product_id,
                category=category,
                variant_id=variant_id,
                label_size=label_size,
                fit_type=fit_val,
                fabric_stretch=stretch_val,
                measurements=m,
            )
            normalized_variants.append(
                {
                    "raw": v_data,
                    "variant_id": variant_id,
                    "label_size": label_size,
                    "fit_val": fit_val,
                    "stretch_val": stretch_val,
                    "measurements": m,
                }
            )

        # 1. Fetch or create Product
        prod = await self.get_product_by_id(session, product_id)
        if not prod:
            prod = Product(product_id=product_id, category=category)
            session.add(prod)
            await session.flush()
        else:
            # Category cannot be changed once created (implicit requirement)
            if prod.category != category:
                raise AppError(
                    code="INVALID_CATEGORY",
                    message=(
                        f"Product '{product_id}' already exists under category '{prod.category}'. "
                        f"Cannot update to '{category}'."
                    ),
                    status_code=400,
                )

        # 2. Process variants
        for prepared in normalized_variants:
            v_data = prepared["raw"]
            variant_id = prepared["variant_id"]
            label_size = prepared["label_size"]
            fit_val = prepared["fit_val"]
            fit_type = FitPreferenceType(fit_val)
            fabric_raw = v_data.get("fabric")
            fabric = str(fabric_raw) if fabric_raw is not None else None
            stretch_val = prepared["stretch_val"]
            fabric_stretch = FabricStretchType(stretch_val)
            merchant_ref_raw = v_data.get("merchantReference") or v_data.get("merchant_reference")
            merchant_ref = str(merchant_ref_raw) if merchant_ref_raw is not None else None

            # Check if variant exists
            var = None
            if prod.id:
                stmt = select(ProductVariant).where(
                    ProductVariant.product_id == prod.id,
                    ProductVariant.variant_id == variant_id,
                )
                res = await session.execute(stmt)
                var = res.scalar_one_or_none()

            if not var:
                var = ProductVariant(
                    product_id=prod.id,
                    variant_id=variant_id,
                    label_size=label_size,
                    fit_type=fit_type,
                    fabric=fabric,
                    fabric_stretch=fabric_stretch,
                    merchant_reference=merchant_ref,
                )
                session.add(var)
                await session.flush()
            else:
                # Update variant metadata if changed
                var.label_size = label_size
                var.fit_type = fit_type
                var.fabric = fabric
                var.fabric_stretch = fabric_stretch
                var.merchant_reference = merchant_ref
                var.updated_at = datetime.now(UTC)

            # Determine next version
            next_ver = 1
            if var.id:
                stmt_v = select(GarmentMeasurementVersion).where(
                    GarmentMeasurementVersion.variant_id == var.id
                )
                res_v = await session.execute(stmt_v)
                existing_versions = res_v.scalars().all()
                if existing_versions:
                    next_ver = max(v.version for v in existing_versions) + 1

            version = GarmentMeasurementVersion(
                variant_id=var.id,
                version=next_ver,
                source=source,
                verification_status=self._resolve_verification_status(
                    v_data.get("verificationStatus") or v_data.get("verification_status"),
                    source,
                ),
            )
            session.add(version)
            await session.flush()

            # Save measurements
            m = prepared["measurements"]
            leg_op = m.get("legOpening") or m.get("leg_opening")
            meas = GarmentMeasurementTable(
                version_id=version.id,
                chest=m.get("chest"),
                waist=m.get("waist"),
                shoulder=m.get("shoulder"),
                sleeve=m.get("sleeve"),
                length=m.get("length"),
                collar=m.get("collar"),
                bicep=m.get("bicep"),
                cuff=m.get("cuff"),
                hip=m.get("hip"),
                thigh=m.get("thigh"),
                rise=m.get("rise"),
                inseam=m.get("inseam"),
                outseam=m.get("outseam"),
                leg_opening=leg_op,
            )
            session.add(meas)

            # Save alteration limits
            alt = v_data.get("alterationLimits") or v_data.get("alteration_limits") or {}
            alt_limits = AlterationLimitTable(
                version_id=version.id,
                waist_min=alt.get("waistMin") or alt.get("waist_min"),
                waist_max=alt.get("waistMax") or alt.get("waist_max"),
                length_min=alt.get("lengthMin") or alt.get("length_min"),
                length_max=alt.get("lengthMax") or alt.get("length_max"),
                sleeve_min=alt.get("sleeveMin") or alt.get("sleeve_min"),
                sleeve_max=alt.get("sleeveMax") or alt.get("sleeve_max"),
            )
            session.add(alt_limits)

        await session.commit()
        # Refresh and return fully loaded product
        res_prod = await self.get_product_by_id(session, product_id)
        if not res_prod:
            raise AppError(
                code="STORAGE_FAILURE",
                message="Failed to retrieve newly created product measurements.",
                status_code=500,
            )
        return res_prod

    async def get_latest_measurements_for_product(
        self, session: AsyncSession, product_id: str
    ) -> list[dict[str, Any]]:
        """Retrieve the latest version of measurements for each variant of a product."""
        prod = await self.get_product_by_id(session, product_id)
        if not prod:
            raise AppError(
                code="PRODUCT_NOT_FOUND",
                message=f"Product '{product_id}' not found.",
                status_code=404,
            )

        output = []
        for var in prod.variants:
            if not var.measurement_versions:
                continue
            latest_v = max(var.measurement_versions, key=lambda v: v.version)
            output.append(self._serialize_variant_version(var, latest_v, prod.category))
        return output

    async def get_latest_variant_measurements(
        self, session: AsyncSession, product_id: str, variant_id: str
    ) -> dict[str, Any]:
        """Retrieve latest measurements for a specific variant."""
        var = await self.get_variant_by_id(session, product_id, variant_id)
        if not var:
            raise AppError(
                code="VARIANT_NOT_FOUND",
                message=f"Variant '{variant_id}' for product '{product_id}' not found.",
                status_code=404,
            )
        if not var.measurement_versions:
            raise AppError(
                code="MEASUREMENTS_NOT_FOUND",
                message=f"No measurements found for variant '{variant_id}'.",
                status_code=404,
            )
        latest_v = max(var.measurement_versions, key=lambda v: v.version)
        prod = await session.get(Product, var.product_id)
        category = prod.category if prod else GarmentCategory.MEN_SHIRT
        return self._serialize_variant_version(var, latest_v, category)

    async def create_new_variant_version(
        self, session: AsyncSession, product_id: str, variant_id: str, v_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Append a new measurement version to a specific variant."""
        var = await self.get_variant_by_id(session, product_id, variant_id)
        if not var:
            raise AppError(
                code="VARIANT_NOT_FOUND",
                message=f"Variant '{variant_id}' for product '{product_id}' not found.",
                status_code=404,
            )

        next_ver = 1
        if var.id:
            stmt_v = select(GarmentMeasurementVersion).where(
                GarmentMeasurementVersion.variant_id == var.id
            )
            res_v = await session.execute(stmt_v)
            existing_versions = res_v.scalars().all()
            if existing_versions:
                next_ver = max(v.version for v in existing_versions) + 1

        source = self._string_value(v_data.get("source")) or "MERCHANT_INGEST"
        m = v_data.get("measurements") or {}
        prod = await session.get(Product, var.product_id)
        category = prod.category if prod else GarmentCategory.MEN_SHIRT
        self._validate_measurement_payload(
            product_id=product_id,
            category=category,
            variant_id=var.variant_id,
            label_size=var.label_size,
            fit_type=var.fit_type.value,
            fabric_stretch=var.fabric_stretch.value,
            measurements=m,
        )

        version = GarmentMeasurementVersion(
            variant=var,
            version=next_ver,
            source=source,
            verification_status=self._resolve_verification_status(
                v_data.get("verificationStatus") or v_data.get("verification_status"),
                source,
            ),
        )
        session.add(version)
        await session.flush()

        leg_op = m.get("legOpening") or m.get("leg_opening")
        meas = GarmentMeasurementTable(
            version_id=version.id,
            chest=m.get("chest"),
            waist=m.get("waist"),
            shoulder=m.get("shoulder"),
            sleeve=m.get("sleeve"),
            length=m.get("length"),
            collar=m.get("collar"),
            bicep=m.get("bicep"),
            cuff=m.get("cuff"),
            hip=m.get("hip"),
            thigh=m.get("thigh"),
            rise=m.get("rise"),
            inseam=m.get("inseam"),
            outseam=m.get("outseam"),
            leg_opening=leg_op,
        )
        session.add(meas)

        alt = v_data.get("alterationLimits") or v_data.get("alteration_limits") or {}
        alt_limits = AlterationLimitTable(
            version_id=version.id,
            waist_min=alt.get("waistMin") or alt.get("waist_min"),
            waist_max=alt.get("waistMax") or alt.get("waist_max"),
            length_min=alt.get("lengthMin") or alt.get("length_min"),
            length_max=alt.get("lengthMax") or alt.get("length_max"),
            sleeve_min=alt.get("sleeveMin") or alt.get("sleeve_min"),
            sleeve_max=alt.get("sleeveMax") or alt.get("sleeve_max"),
        )
        session.add(alt_limits)
        await session.commit()
        session.expire_all()

        # Re-fetch latest
        return await self.get_latest_variant_measurements(session, product_id, variant_id)

    async def bulk_import_measurements(
        self, session: AsyncSession, content: bytes, file_type: Literal["csv", "excel"]
    ) -> dict[str, Any]:
        """Perform bulk import of garment measurements, keeping track of job metrics and errors."""
        job_id = str(uuid.uuid4())
        job = MeasurementImportJob(
            id=job_id,
            status="PENDING",
            total_rows=0,
            success_rows=0,
            error_rows=0,
        )
        session.add(job)
        await session.commit()

        # 1. Parse raw rows
        if file_type == "csv":
            raw_rows, parse_errors = parse_csv(content)
        else:
            raw_rows, parse_errors = parse_excel(content)

        if parse_errors:
            # File level parsing error
            job.status = "FAILED"
            job.error_rows = len(parse_errors)
            for pe in parse_errors:
                err_row = MeasurementImportError(
                    job_id=job_id,
                    row_number=pe["row"],
                    field=pe["field"],
                    error_message=pe["message"],
                )
                session.add(err_row)
            await session.commit()
            return {
                "jobId": job_id,
                "status": "FAILED",
                "totalRows": 0,
                "successRows": 0,
                "errorRows": len(parse_errors),
                "errors": parse_errors,
                "warnings": [],
            }

        # 2. Process row validations, conversions and checks
        valid_rows, errors, warnings = process_import_data(raw_rows)

        # 3. Save valid variants to DB
        grouped_by_product: dict[str, list[dict[str, Any]]] = {}
        for vr in valid_rows:
            p_id = vr["productId"]
            grouped_by_product.setdefault(p_id, []).append(vr)

        success_count = 0
        for p_id, prod_rows in grouped_by_product.items():
            category = GarmentCategory(prod_rows[0]["category"])
            variants_payload = []
            for vr in prod_rows:
                v_payload = {
                    "variantId": vr["variantId"],
                    "labelSize": vr["labelSize"],
                    "fitType": vr["fitType"],
                    "fabric": vr.get("fabric"),
                    "fabricStretch": vr["fabricStretch"],
                    "merchantReference": vr.get("merchantReference"),
                    "measurements": {
                        "chest": vr.get("chest"),
                        "waist": vr.get("waist"),
                        "shoulder": vr.get("shoulder"),
                        "sleeve": vr.get("sleeve"),
                        "length": vr.get("length"),
                        "collar": vr.get("collar"),
                        "bicep": vr.get("bicep"),
                        "cuff": vr.get("cuff"),
                        "hip": vr.get("hip"),
                        "thigh": vr.get("thigh"),
                        "rise": vr.get("rise"),
                        "inseam": vr.get("inseam"),
                        "outseam": vr.get("outseam"),
                        "leg_opening": vr.get("leg_opening"),
                    },
                    "alterationLimits": {
                        "waistMin": vr.get("alterationWaistMin"),
                        "waistMax": vr.get("alterationWaistMax"),
                        "lengthMin": vr.get("alterationLengthMin"),
                        "lengthMax": vr.get("alterationLengthMax"),
                        "sleeveMin": vr.get("alterationSleeveMin"),
                        "sleeveMax": vr.get("alterationSleeveMax"),
                    },
                }
                variants_payload.append(v_payload)

            try:
                # We reuse the robust create_or_update service method!
                # We need a separate sub-session/flush or run it within this session
                await self.create_or_update_product_measurements(
                    session=session,
                    product_id=p_id,
                    category=category,
                    variants_data=variants_payload,
                    source="BULK_IMPORT",
                )
                success_count += len(prod_rows)
            except Exception as ex:
                # If product ingestion fails, add it to errors
                for vr in prod_rows:
                    errors.append(
                        {
                            "row": vr["_row_number"],
                            "field": "product",
                            "message": f"Failed to ingest product group '{p_id}': {str(ex)}",
                        }
                    )

        # 4. Save job errors to DB
        for err in errors:
            err_row = MeasurementImportError(
                job_id=job_id,
                row_number=err["row"],
                field=err["field"],
                error_message=err["message"],
            )
            session.add(err_row)

        # Update Job status
        job.status = "COMPLETED"
        job.total_rows = len(raw_rows)
        job.success_rows = success_count
        job.error_rows = len(errors)
        await session.commit()

        return {
            "jobId": job_id,
            "status": "COMPLETED",
            "totalRows": len(raw_rows),
            "successRows": success_count,
            "errorRows": len(errors),
            "errors": errors,
            "warnings": warnings,
        }

    def _serialize_variant_version(
        self, var: ProductVariant, version: GarmentMeasurementVersion, category: GarmentCategory
    ) -> dict[str, Any]:
        """Convert ORM models to a structured dict matching response schema."""
        m = version.measurements
        alt = version.alteration_limits
        return {
            "productId": var.product.product_id if var.product else None,
            "variantId": var.variant_id,
            "labelSize": var.label_size,
            "category": category,
            "fitType": var.fit_type,
            "fabric": var.fabric,
            "fabricStretch": var.fabric_stretch,
            "merchantReference": var.merchant_reference,
            "version": version.version,
            "source": version.source,
            "verificationStatus": version.verification_status,
            "createdAt": version.created_at,
            "measurements": {
                "chest": m.chest,
                "waist": m.waist,
                "shoulder": m.shoulder,
                "sleeve": m.sleeve,
                "length": m.length,
                "collar": m.collar,
                "bicep": m.bicep,
                "cuff": m.cuff,
                "hip": m.hip,
                "thigh": m.thigh,
                "rise": m.rise,
                "inseam": m.inseam,
                "outseam": m.outseam,
                "legOpening": m.leg_opening,
            },
            "alterationLimits": {
                "waistMin": alt.waist_min,
                "waistMax": alt.waist_max,
                "lengthMin": alt.length_min,
                "lengthMax": alt.length_max,
                "sleeveMin": alt.sleeve_min,
                "sleeveMax": alt.sleeve_max,
            },
        }

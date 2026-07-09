"""Importer for CSV and Excel bulk garment measurements."""

from __future__ import annotations

import csv
import io
from typing import Any

import openpyxl

from app.validation.garment_rules import (
    check_measurement_warnings,
    check_missing_measurements,
    check_size_progression_warnings,
    validate_row_fields,
)

COLUMN_MAP = {
    "productid": "productId",
    "product_id": "productId",
    "variantid": "variantId",
    "variant_id": "variantId",
    "labelsize": "labelSize",
    "label_size": "labelSize",
    "size": "labelSize",
    "category": "category",
    "fittype": "fitType",
    "fit_type": "fitType",
    "fabric": "fabric",
    "fabricstretch": "fabricStretch",
    "fabric_stretch": "fabricStretch",
    "unit": "unit",
    "merchantreference": "merchantReference",
    "merchant_reference": "merchantReference",
    # Upper-body
    "chest": "chest",
    "waist": "waist",
    "shoulder": "shoulder",
    "sleeve": "sleeve",
    "length": "length",
    "collar": "collar",
    "bicep": "bicep",
    "cuff": "cuff",
    # Lower-body
    "hip": "hip",
    "thigh": "thigh",
    "rise": "rise",
    "inseam": "inseam",
    "outseam": "outseam",
    "legopening": "leg_opening",
    "leg_opening": "leg_opening",
    # Alterations
    "alterationwaistmin": "alterationWaistMin",
    "alteration_waist_min": "alterationWaistMin",
    "alterationwaistmax": "alterationWaistMax",
    "alteration_waist_max": "alterationWaistMax",
    "alterationlengthmin": "alterationLengthMin",
    "alteration_length_min": "alterationLengthMin",
    "alterationlengthmax": "alterationLengthMax",
    "alteration_length_max": "alterationLengthMax",
    "alterationsleevemin": "alterationSleeveMin",
    "alteration_sleeve_min": "alterationSleeveMin",
    "alterationsleevemax": "alterationSleeveMax",
    "alteration_sleeve_max": "alterationSleeveMax",
}

MEASUREMENT_FIELDS = [
    "chest",
    "waist",
    "shoulder",
    "sleeve",
    "length",
    "collar",
    "bicep",
    "cuff",
    "hip",
    "thigh",
    "rise",
    "inseam",
    "outseam",
    "leg_opening",
    "alterationWaistMin",
    "alterationWaistMax",
    "alterationLengthMin",
    "alterationLengthMax",
    "alterationSleeveMin",
    "alterationSleeveMax",
]


def _normalize_headers(headers: list[str]) -> list[str]:
    """Map headers to normalized internal field names."""
    normalized = []
    for h in headers:
        clean = str(h).strip().lower().replace(" ", "").replace("-", "_")
        normalized.append(COLUMN_MAP.get(clean, h))
    return normalized


def _convert_row_to_cm(row: dict[str, Any]) -> dict[str, Any]:
    """Convert measurement values in a row to centimeters if the unit is inches (IN)."""
    unit = str(row.get("unit", "CM")).strip().upper()
    if unit != "IN":
        return row

    # 1 inch = 2.54 cm
    scale = 2.54
    converted = dict(row)
    import contextlib

    for field in MEASUREMENT_FIELDS:
        val = row.get(field)
        if val is not None:
            with contextlib.suppress(ValueError, TypeError):
                converted[field] = round(float(val) * scale, 2)
    converted["unit"] = "CM"
    return converted


def parse_csv(content: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Parse CSV bytes.
    Returns tuple: (rows, errors)
    """
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    text = content.decode("utf-8", errors="ignore")
    reader = csv.reader(io.StringIO(text))

    try:
        headers = next(reader)
    except StopIteration:
        errors.append({"row": 0, "field": "file", "message": "CSV file is empty."})
        return rows, errors

    norm_headers = _normalize_headers(headers)

    # Required columns check
    req = ["productId", "variantId", "labelSize", "category", "fitType", "fabricStretch"]
    missing_cols = [r for r in req if r not in norm_headers]
    if missing_cols:
        errors.append(
            {
                "row": 1,
                "field": "headers",
                "message": f"Missing required columns: {', '.join(missing_cols)}",
            }
        )
        return rows, errors

    row_num = 1
    for r in reader:
        row_num += 1
        if not r or all(not str(x).strip() for x in r):
            continue  # Skip empty rows

        row_dict: dict[str, Any] = {}
        for i, val in enumerate(r):
            if i < len(norm_headers):
                field_name = norm_headers[i]
                clean_val = str(val).strip()
                if not clean_val:
                    row_dict[field_name] = None
                elif field_name in MEASUREMENT_FIELDS:
                    try:
                        row_dict[field_name] = float(clean_val)
                    except ValueError:
                        row_dict[field_name] = clean_val  # Pass string to validator
                else:
                    row_dict[field_name] = clean_val

        row_dict["_row_number"] = row_num
        rows.append(row_dict)

    return rows, errors


def parse_excel(content: bytes) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Parse Excel (.xlsx) bytes.
    Returns tuple: (rows, errors)
    """
    rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    try:
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = wb.active
        if not sheet:
            errors.append({"row": 0, "field": "file", "message": "Excel file has no active sheet."})
            return rows, errors
    except Exception as e:
        errors.append(
            {
                "row": 0,
                "field": "file",
                "message": f"Failed to parse Excel file: {str(e)}",
            }
        )
        return rows, errors

    iterator = sheet.iter_rows(values_only=True)
    try:
        headers = next(iterator)
    except StopIteration:
        errors.append({"row": 0, "field": "file", "message": "Excel file is empty."})
        return rows, errors

    if not headers:
        errors.append({"row": 0, "field": "file", "message": "Excel headers are missing."})
        return rows, errors

    str_headers = [str(h) for h in headers if h is not None]
    norm_headers = _normalize_headers(str_headers)

    # Required columns check
    req = ["productId", "variantId", "labelSize", "category", "fitType", "fabricStretch"]
    missing_cols = [r for r in req if r not in norm_headers]
    if missing_cols:
        errors.append(
            {
                "row": 1,
                "field": "headers",
                "message": f"Missing required columns: {', '.join(missing_cols)}",
            }
        )
        return rows, errors

    row_num = 1
    for r in iterator:
        row_num += 1
        if not r or all(x is None or not str(x).strip() for x in r):
            continue  # Skip empty rows

        row_dict: dict[str, Any] = {}
        for i, val in enumerate(r):
            if i < len(norm_headers):
                field_name = norm_headers[i]
                if val is None or not str(val).strip():
                    row_dict[field_name] = None
                elif field_name in MEASUREMENT_FIELDS:
                    try:
                        row_dict[field_name] = float(val)
                    except ValueError:
                        row_dict[field_name] = str(val).strip()
                else:
                    row_dict[field_name] = str(val).strip()

        row_dict["_row_number"] = row_num
        rows.append(row_dict)

    return rows, errors


def process_import_data(
    raw_rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Process, convert, validate, and check quality warnings for imported rows.
    Returns: (valid_rows, errors, warnings)
    """
    valid_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    # Track duplicate variants inside the file
    seen_variants: dict[tuple[str, str], int] = {}

    for r in raw_rows:
        row_idx = r["_row_number"]
        p_id = r.get("productId")
        v_id = r.get("variantId")

        # Basic presence check for duplicate variants
        if p_id and v_id:
            key = (p_id, v_id)
            if key in seen_variants:
                errors.append(
                    {
                        "row": row_idx,
                        "field": "variantId",
                        "message": (
                            f"Duplicate variant '{v_id}' for product '{p_id}' "
                            f"already seen in row {seen_variants[key]}."
                        ),
                    }
                )
                continue
            seen_variants[key] = row_idx

        # 1. Structural row validations
        row_errors = validate_row_fields(r)
        if row_errors:
            for field, msg in row_errors.items():
                errors.append({"row": row_idx, "field": field, "message": msg})
            continue

        # 2. Check missing required measurements
        missing = check_missing_measurements(r)
        if missing:
            for msg in missing:
                errors.append({"row": row_idx, "field": "measurements", "message": msg})
            continue

        # 3. Unit conversion (IN -> CM)
        conv_row = _convert_row_to_cm(r)

        # 4. Outlier checks (warnings)
        row_warnings = check_measurement_warnings(conv_row)
        for w in row_warnings:
            warnings.append({"row": row_idx, "field": w["field"], "message": w["message"]})

        valid_rows.append(conv_row)

    # 5. Global progression quality checks across all valid rows grouped by product
    by_product: dict[str, list[dict[str, Any]]] = {}
    for vr in valid_rows:
        p_id = vr["productId"]
        by_product.setdefault(p_id, []).append(vr)

    for p_id, prod_rows in by_product.items():
        prog_warnings = check_size_progression_warnings(prod_rows)
        for pw in prog_warnings:
            # Associate warning with the first matching row of this product group in the file
            row_idx = prod_rows[0]["_row_number"]
            warnings.append(
                {
                    "row": row_idx,
                    "field": pw["field"],
                    "message": f"Product '{p_id}': {pw['message']}",
                }
            )

    return valid_rows, errors, warnings

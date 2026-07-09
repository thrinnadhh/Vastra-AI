"""Garment measurement validation and quality check rules."""

from __future__ import annotations

from typing import Any

from app.models.domain import FabricStretchType, FitPreferenceType, GarmentCategory

# Hard boundaries (errors)
IMPOSSIBLE_BOUNDS = {
    # Upper-body
    "chest": (15.0, 300.0),
    "waist": (15.0, 300.0),
    "shoulder": (5.0, 250.0),
    "sleeve": (5.0, 250.0),
    "length": (10.0, 300.0),
    "collar": (5.0, 150.0),
    "bicep": (2.0, 120.0),
    "cuff": (2.0, 100.0),
    # Lower-body
    "hip": (15.0, 350.0),
    "thigh": (5.0, 180.0),
    "rise": (5.0, 100.0),
    "inseam": (10.0, 250.0),
    "outseam": (15.0, 300.0),
    "leg_opening": (2.0, 100.0),
}

# Standard realistic bounds (outliers trigger warnings)
OUTLIER_BOUNDS = {
    "chest": (40.0, 200.0),
    "waist": (40.0, 200.0),
    "shoulder": (20.0, 100.0),
    "sleeve": (20.0, 120.0),
    "length": (30.0, 180.0),
    "collar": (20.0, 70.0),
    "bicep": (10.0, 60.0),
    "cuff": (5.0, 40.0),
    "hip": (40.0, 220.0),
    "thigh": (20.0, 100.0),
    "rise": (15.0, 50.0),
    "inseam": (30.0, 150.0),
    "outseam": (40.0, 180.0),
    "leg_opening": (8.0, 60.0),
}

SIZE_HIERARCHY = {
    "3XS": 5,
    "XXS": 10,
    "XS": 20,
    "S": 30,
    "M": 40,
    "L": 50,
    "XL": 60,
    "XXL": 70,
    "XXXL": 80,
    "4XL": 90,
    "5XL": 100,
    # Numeric sizes
    "24": 24,
    "26": 26,
    "28": 28,
    "29": 29,
    "30": 30,
    "31": 31,
    "32": 32,
    "33": 33,
    "34": 34,
    "36": 36,
    "38": 38,
    "40": 40,
    "42": 42,
    "44": 44,
    "46": 46,
    "48": 48,
    "50": 50,
    "52": 52,
    "54": 54,
}


def is_upper_body(category: GarmentCategory | str) -> bool:
    """Determine if category belongs to upper-body garments."""
    return category in (
        GarmentCategory.MEN_SHIRT,
        GarmentCategory.TSHIRT,
        GarmentCategory.MEN_KURTA,
        GarmentCategory.WOMEN_KURTI,
        GarmentCategory.SIMPLE_DRESS,
    )


def is_lower_body(category: GarmentCategory | str) -> bool:
    """Determine if category belongs to lower-body garments."""
    return category in (GarmentCategory.TROUSERS, GarmentCategory.JEANS)


def validate_row_fields(row: dict[str, Any]) -> dict[str, str]:
    """
    Perform structural validation on basic row fields.
    Returns dict mapping field -> error message.
    """
    errors: dict[str, str] = {}
    # Product ID validation
    p_id = row.get("productId")
    if not p_id:
        errors["productId"] = "Product ID is required."

    # Variant ID validation
    v_id = row.get("variantId")
    if not v_id:
        errors["variantId"] = "Variant ID is required."

    # Label size validation
    l_size = row.get("labelSize")
    if not l_size:
        errors["labelSize"] = "Label size is required."

    # Category validation
    cat_str = row.get("category")
    if not cat_str:
        errors["category"] = "Category is required."
    elif cat_str not in GarmentCategory.__members__:
        errors["category"] = (
            f"Invalid category '{cat_str}'. Supported: {', '.join(GarmentCategory.__members__)}"
        )

    # Fit type validation
    fit_str = row.get("fitType")
    if not fit_str:
        errors["fitType"] = "Fit type is required."
    elif fit_str not in FitPreferenceType.__members__:
        errors["fitType"] = (
            f"Invalid fitType '{fit_str}'. Supported: {', '.join(FitPreferenceType.__members__)}"
        )

    # Fabric stretch validation
    stretch_str = row.get("fabricStretch")
    if not stretch_str:
        errors["fabricStretch"] = "Fabric stretch is required."
    elif stretch_str not in FabricStretchType.__members__:
        errors["fabricStretch"] = (
            f"Invalid fabricStretch '{stretch_str}'. "
            f"Supported: {', '.join(FabricStretchType.__members__)}"
        )

    # Positive measurement values
    for field, val in row.items():
        if field in IMPOSSIBLE_BOUNDS and val is not None:
            try:
                f_val = float(val)
                if f_val <= 0:
                    errors[field] = f"Measurement '{field}' must be positive. Provided: {f_val}."
                else:
                    # Check impossible bounds
                    bounds = IMPOSSIBLE_BOUNDS[field]
                    if f_val < bounds[0] or f_val > bounds[1]:
                        errors[field] = (
                            f"Measurement '{field}' has impossible value {f_val} cm. "
                            f"Must be between {bounds[0]} and {bounds[1]} cm."
                        )
            except (ValueError, TypeError):
                errors[field] = f"Measurement '{field}' must be a number."

    return errors


def check_missing_measurements(row: dict[str, Any]) -> list[str]:
    """Check for missing critical or required measurements."""
    errors: list[str] = []
    cat = row.get("category")
    if not cat:
        return errors

    # If it's upper body, chest is required
    if is_upper_body(cat):
        if row.get("chest") is None:
            errors.append("Missing required measurement 'chest' for upper-body garment.")
    # If it's lower body, waist is required
    elif is_lower_body(cat):
        if row.get("waist") is None:
            errors.append("Missing required measurement 'waist' for lower-body garment.")
        if row.get("inseam") is None and row.get("outseam") is None:
            errors.append(
                "Missing required measurement 'inseam' or 'outseam' for lower-body garment."
            )

    return errors


def check_measurement_warnings(row: dict[str, Any]) -> list[dict[str, str]]:
    """Detect outlier measurement values (warnings)."""
    warnings = []
    for field, val in row.items():
        if field in OUTLIER_BOUNDS and val is not None:
            try:
                f_val = float(val)
                bounds = OUTLIER_BOUNDS[field]
                if f_val < bounds[0] or f_val > bounds[1]:
                    warnings.append(
                        {
                            "field": field,
                            "message": (
                                f"Measurement '{field}' ({f_val} cm) is an outlier. "
                                f"Standard range: {bounds[0]} - {bounds[1]} cm."
                            ),
                        }
                    )
            except (ValueError, TypeError):
                pass
    return warnings


def check_size_progression_warnings(variants: list[dict[str, Any]]) -> list[dict[str, str]]:
    """
    Quality checks across size variants of the same product:
    - Non-monotonic size progression (e.g. XL smaller than L)
    - Sleeve increasing abnormally (> 15 cm step)
    - Same measurements for every size
    """
    warnings: list[dict[str, str]] = []
    if len(variants) < 2:
        return warnings

    # Sort variants using the size hierarchy order
    def get_size_rank(v: dict[str, Any]) -> int:
        sz = str(v.get("labelSize", "")).upper()
        return SIZE_HIERARCHY.get(sz, 999)

    sorted_variants = sorted(variants, key=get_size_rank)
    # Filter out variants that don't match the size hierarchy
    sorted_variants = [v for v in sorted_variants if get_size_rank(v) != 999]

    if len(sorted_variants) < 2:
        return warnings

    is_upper = is_upper_body(sorted_variants[0].get("category", ""))

    # 1. Non-monotonic check and abnormal sleeve increase
    for i in range(len(sorted_variants) - 1):
        v1 = sorted_variants[i]
        v2 = sorted_variants[i + 1]
        s1, s2 = v1["labelSize"], v2["labelSize"]

        # Check key measurement (chest for upper, waist/hip for lower)
        key_f = "chest" if is_upper else "waist"
        val1, val2 = v1.get(key_f), v2.get(key_f)

        if val1 is not None and val2 is not None and float(val2) < float(val1):
            warnings.append(
                {
                    "field": "labelSize",
                    "message": (
                        f"Non-monotonic size progression: Size '{s2}' has smaller "
                        f"{key_f} ({val2} cm) than size '{s1}' ({val1} cm)."
                    ),
                }
            )

        # Check abnormal sleeve increase (> 15 cm)
        sl1, sl2 = v1.get("sleeve"), v2.get("sleeve")
        if sl1 is not None and sl2 is not None:
            diff = float(sl2) - float(sl1)
            if diff > 15.0:
                warnings.append(
                    {
                        "field": "sleeve",
                        "message": (
                            f"Sleeve length increases abnormally by {diff:.1f} cm "
                            f"between size '{s1}' and size '{s2}'."
                        ),
                    }
                )

    # 2. Same measurements for every size (only check if we have 3 or more sizes)
    if len(sorted_variants) >= 3:
        key_f = "chest" if is_upper else "waist"
        values = [v.get(key_f) for v in sorted_variants if v.get(key_f) is not None]
        if len(values) == len(sorted_variants) and len(set(values)) == 1:
            warnings.append(
                {
                    "field": key_f,
                    "message": f"Same measurements ({values[0]} cm) for every size detected.",
                }
            )

    return warnings

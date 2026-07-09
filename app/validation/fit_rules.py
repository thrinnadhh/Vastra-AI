"""Body measurement and category requirement validation rules."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

# Realistic bounds in centimeters
MEASUREMENT_BOUNDS = {
    "height": (50.0, 300.0),
    "chest": (30.0, 250.0),
    "waist": (30.0, 250.0),
    "hip": (30.0, 250.0),
    "shoulder": (10.0, 150.0),
    "sleeve": (10.0, 150.0),
    "neck": (10.0, 150.0),
    "inseam": (20.0, 200.0),
    "outseam": (20.0, 200.0),
    "thigh": (10.0, 120.0),
}


@lru_cache(maxsize=1)
def load_category_requirements() -> dict[str, list[str]]:
    """Load category measurement requirements from configuration file."""
    config_path = Path(__file__).resolve().parents[2] / "configs" / "category_requirements.yaml"
    if not config_path.exists():
        return {}
    with config_path.open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        return {}
    categories = data.get("categories", {})
    return categories if isinstance(categories, dict) else {}


def validate_body_measurements(measurements: dict[str, float | None]) -> list[str]:
    """
    Validate measurement values against realistic limits.
    Returns list of error messages (empty if valid).
    """
    errors: list[str] = []
    for field, val in measurements.items():
        if val is None:
            continue

        if val <= 0:
            errors.append(f"Measurement '{field}' must be positive. Provided: {val}.")
            continue

        bounds = MEASUREMENT_BOUNDS.get(field)
        if bounds:
            min_val, max_val = bounds
            if val < min_val or val > max_val:
                errors.append(
                    f"Measurement '{field}' is unrealistic ({val} cm). "
                    f"Must be between {min_val} and {max_val} cm."
                )
    return errors


def validate_category_requirements(
    category: str, measurements: dict[str, float | None]
) -> list[str]:
    """
    Verify if all required measurements for a clothing category are present.
    Returns list of missing field names.
    """
    requirements = load_category_requirements()
    required_fields = requirements.get(category, [])
    return [field for field in required_fields if measurements.get(field) is None]

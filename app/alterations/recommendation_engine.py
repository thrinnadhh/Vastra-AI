"""Deterministic alteration recommendation engine."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.api.schemas.alterations import (
    AlterationEstimateRequest,
    AlterationFeasibility,
    AlterationOperation,
)

REGION_ORDER = (
    "shoulder",
    "sleeve",
    "length",
    "inseam",
    "outseam",
    "waist",
    "hip",
    "thigh",
)
LENGTH_REGIONS = {"sleeve", "length", "inseam", "outseam"}
EXPANSION_OPERATIONS = {AlterationOperation.EXPAND, AlterationOperation.LENGTHEN}
FEASIBILITY_RANK = {
    AlterationFeasibility.LIKELY: 3,
    AlterationFeasibility.UNCERTAIN: 2,
    AlterationFeasibility.UNLIKELY: 1,
    AlterationFeasibility.NOT_SUPPORTED: 0,
}


@dataclass(frozen=True)
class RegionRule:
    """Operation mapping and limit bucket for a measurement region."""

    reduce_or_shorten: AlterationOperation
    expand_or_lengthen: AlterationOperation
    limit_key: str


@dataclass(frozen=True)
class AlterationRuleSet:
    """Parsed alteration rules loaded from configs/alteration_rules.yaml."""

    version: str
    tolerance_cm: float
    default_confidence: dict[str, float]
    default_max_alteration_cm: dict[str, dict[str, float]]
    region_operations: dict[str, RegionRule]
    major_shoulder_threshold_cm: float
    complex_change_threshold_cm: float
    fabric_stretch_adjustment_cm: dict[str, float]


def _config_path() -> Path:
    return Path(__file__).resolve().parents[2] / "configs" / "alteration_rules.yaml"


@lru_cache(maxsize=1)
def load_alteration_rules() -> AlterationRuleSet:
    """Load and parse versioned alteration rules."""
    with _config_path().open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        msg = "alteration_rules.yaml must contain a mapping"
        raise ValueError(msg)

    return AlterationRuleSet(
        version=str(data.get("version", "unknown")),
        tolerance_cm=float(data.get("tolerance_cm", 0.5)),
        default_confidence=_float_map(data.get("default_confidence", {})),
        default_max_alteration_cm=_nested_float_map(data.get("default_max_alteration_cm", {})),
        region_operations=_region_rules(data.get("region_operations", {})),
        major_shoulder_threshold_cm=float(data.get("major_shoulder_threshold_cm", 1.0)),
        complex_change_threshold_cm=float(data.get("complex_change_threshold_cm", 3.0)),
        fabric_stretch_adjustment_cm=_float_map(data.get("fabric_stretch_adjustment_cm", {})),
    )


def _float_map(raw: Any) -> dict[str, float]:
    if not isinstance(raw, dict):
        return {}
    return {str(key): float(value) for key, value in raw.items() if isinstance(value, int | float)}


def _nested_float_map(raw: Any) -> dict[str, dict[str, float]]:
    if not isinstance(raw, dict):
        return {}
    parsed: dict[str, dict[str, float]] = {}
    for region, values in raw.items():
        if not isinstance(values, dict):
            continue
        parsed[str(region)] = _float_map(values)
    return parsed


def _region_rules(raw: Any) -> dict[str, RegionRule]:
    if not isinstance(raw, dict):
        return {}
    parsed: dict[str, RegionRule] = {}
    for region, values in raw.items():
        if not isinstance(values, dict):
            continue
        reduce_operation = values.get("reduce_or_shorten")
        expand_operation = values.get("expand_or_lengthen")
        limit_key = values.get("limit_key")
        if not all(
            isinstance(value, str) for value in (reduce_operation, expand_operation, limit_key)
        ):
            continue
        parsed[str(region)] = RegionRule(
            reduce_or_shorten=AlterationOperation(str(reduce_operation)),
            expand_or_lengthen=AlterationOperation(str(expand_operation)),
            limit_key=str(limit_key),
        )
    return parsed


class AlterationRecommendationEngine:
    """Rules-based and explainable alteration estimator."""

    def __init__(self, rules: AlterationRuleSet | None = None) -> None:
        self.rules = rules or load_alteration_rules()

    def estimate(self, payload: AlterationEstimateRequest) -> dict[str, Any]:
        """Return deterministic alteration estimate payload."""
        operations = [
            operation
            for region in REGION_ORDER
            if (operation := self._operation_for_region(payload, region)) is not None
        ]
        return {
            "baseVariant": payload.selected_variant.variant_id,
            "baseLabelSize": payload.selected_variant.label_size,
            "recommendedOperations": operations,
            "noAlterationRequired": len(operations) == 0,
            "ruleVersion": self.rules.version,
        }

    def _operation_for_region(
        self, payload: AlterationEstimateRequest, region: str
    ) -> dict[str, Any] | None:
        target = self._measurement(payload.target_garment_measurements.model_dump(), region)
        actual = self._measurement(payload.actual_garment_measurements.model_dump(), region)
        if target is None or actual is None:
            return None

        delta = round(actual - target, 2)
        amount = round(abs(delta), 2)
        if amount <= self.rules.tolerance_cm:
            return None

        rule = self.rules.region_operations.get(region)
        if rule is None:
            return None

        operation = rule.reduce_or_shorten if delta > 0 else rule.expand_or_lengthen
        feasibility = AlterationFeasibility.LIKELY
        flags: list[str] = []
        tailor_confirmation_required = False

        limit = self._alteration_limit(payload, rule.limit_key, operation)
        if amount > limit:
            feasibility = AlterationFeasibility.NOT_SUPPORTED
            flags.append(f"Amount exceeds documented {rule.limit_key} alteration limit.")
            tailor_confirmation_required = True

        if operation in EXPANSION_OPERATIONS:
            feasibility, tailor_confirmation_required = self._apply_expansion_rules(
                payload=payload,
                region=region,
                amount=amount,
                feasibility=feasibility,
                flags=flags,
                tailor_confirmation_required=tailor_confirmation_required,
            )

        feasibility, tailor_confirmation_required = self._apply_construction_risks(
            payload=payload,
            region=region,
            amount=amount,
            feasibility=feasibility,
            flags=flags,
            tailor_confirmation_required=tailor_confirmation_required,
        )

        reason = self._reason(
            operation=operation,
            region=region,
            amount=amount,
            feasibility=feasibility,
            flags=flags,
        )
        return {
            "operation": operation,
            "region": region,
            "amountCm": amount,
            "feasibility": feasibility,
            "confidence": self._confidence(feasibility, flags),
            "reason": reason,
            "tailorConfirmationRequired": tailor_confirmation_required,
            "flags": flags,
            "ruleVersion": self.rules.version,
        }

    def _measurement(self, measurements: dict[str, float | None], region: str) -> float | None:
        return measurements.get(region)

    def _alteration_limit(
        self, payload: AlterationEstimateRequest, limit_key: str, operation: AlterationOperation
    ) -> float:
        limits = payload.alteration_limits
        if limit_key == "sleeve":
            explicit = (
                limits.sleeve_min
                if operation in {AlterationOperation.SHORTEN, AlterationOperation.SLEEVE_SHORTEN}
                else limits.sleeve_max
            )
        elif limit_key == "length":
            explicit = (
                limits.length_min
                if operation != AlterationOperation.LENGTHEN
                else limits.length_max
            )
        elif limit_key == "waist":
            explicit = (
                limits.waist_min
                if operation in {AlterationOperation.REDUCE, AlterationOperation.WAIST_TAKE_IN}
                else limits.waist_max
            )
        else:
            explicit = None
        if explicit is not None:
            return abs(float(explicit))

        direction = "expand" if operation in EXPANSION_OPERATIONS else "shorten"
        if operation in {
            AlterationOperation.REDUCE,
            AlterationOperation.TAPER,
            AlterationOperation.WAIST_TAKE_IN,
        }:
            direction = "reduce"
        defaults = self.rules.default_max_alteration_cm.get(limit_key, {})
        return defaults.get(direction, defaults.get("shorten", 0.0))

    def _apply_expansion_rules(
        self,
        *,
        payload: AlterationEstimateRequest,
        region: str,
        amount: float,
        feasibility: AlterationFeasibility,
        flags: list[str],
        tailor_confirmation_required: bool,
    ) -> tuple[AlterationFeasibility, bool]:
        seam_allowance = payload.construction_metadata.seam_allowance_cm.get(region)
        if seam_allowance is None:
            flags.append("Documented seam allowance is missing.")
            return self._min_feasibility(feasibility, AlterationFeasibility.UNCERTAIN), True
        if amount > seam_allowance:
            flags.append("Expansion exceeds documented seam allowance.")
            return AlterationFeasibility.NOT_SUPPORTED, True
        return feasibility, tailor_confirmation_required

    def _apply_construction_risks(
        self,
        *,
        payload: AlterationEstimateRequest,
        region: str,
        amount: float,
        feasibility: AlterationFeasibility,
        flags: list[str],
        tailor_confirmation_required: bool,
    ) -> tuple[AlterationFeasibility, bool]:
        if region == "shoulder":
            tailor_confirmation_required = True
            if amount > self.rules.major_shoulder_threshold_cm:
                flags.append("Major shoulder alteration is not recommended automatically.")
                feasibility = AlterationFeasibility.NOT_SUPPORTED
            else:
                flags.append("Shoulder alteration requires tailor confirmation.")
                feasibility = self._min_feasibility(feasibility, AlterationFeasibility.UNCERTAIN)

        if self._region_applies(payload.lining.regions, region) and payload.lining.present:
            flags.append("Lined garment may require opening and resetting lining.")
            feasibility = self._min_feasibility(feasibility, AlterationFeasibility.UNCERTAIN)
            tailor_confirmation_required = True

        if self._region_applies(payload.embroidery_placement, region):
            flags.append("Embroidery placement may be affected.")
            feasibility = self._min_feasibility(feasibility, AlterationFeasibility.UNLIKELY)
            tailor_confirmation_required = True

        if self._region_applies(payload.zip_placement, region):
            flags.append("Zip placement may interfere with alteration.")
            feasibility = self._min_feasibility(feasibility, AlterationFeasibility.UNCERTAIN)
            tailor_confirmation_required = True

        if self._region_applies(payload.pocket_placement, region):
            flags.append("Pocket placement may interfere with alteration.")
            feasibility = self._min_feasibility(feasibility, AlterationFeasibility.UNCERTAIN)
            tailor_confirmation_required = True

        if self._region_applies(payload.construction_metadata.complex_regions, region):
            flags.append("Construction metadata marks this region as complex.")
            feasibility = self._min_feasibility(feasibility, AlterationFeasibility.UNCERTAIN)
            tailor_confirmation_required = True

        if self._region_applies(payload.construction_metadata.unsupported_regions, region):
            flags.append("Construction metadata marks this region as unsupported.")
            feasibility = AlterationFeasibility.NOT_SUPPORTED
            tailor_confirmation_required = True

        if amount > self.rules.complex_change_threshold_cm:
            flags.append("Change amount is large enough to require tailor confirmation.")
            feasibility = self._min_feasibility(feasibility, AlterationFeasibility.UNCERTAIN)
            tailor_confirmation_required = True

        return feasibility, tailor_confirmation_required

    def _region_applies(self, placements: list[str], region: str) -> bool:
        normalized = {placement.lower() for placement in placements}
        return "all" in normalized or region.lower() in normalized

    def _min_feasibility(
        self, current: AlterationFeasibility, maximum: AlterationFeasibility
    ) -> AlterationFeasibility:
        if FEASIBILITY_RANK[current] <= FEASIBILITY_RANK[maximum]:
            return current
        return maximum

    def _confidence(self, feasibility: AlterationFeasibility, flags: list[str]) -> float:
        base = self.rules.default_confidence.get(feasibility.value, 0.5)
        confidence = base - min(len(flags) * 0.04, 0.2)
        return round(max(0.0, min(confidence, 0.99)), 2)

    def _reason(
        self,
        *,
        operation: AlterationOperation,
        region: str,
        amount: float,
        feasibility: AlterationFeasibility,
        flags: list[str],
    ) -> str:
        base = (
            f"{operation.value} {region} by {amount:.1f} cm is {feasibility.value}; "
            "feasibility is an estimate and is not guaranteed."
        )
        if not flags:
            return base
        return f"{base} Flags: {' '.join(flags)}"

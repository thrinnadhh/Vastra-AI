"""Deterministic, rules-based fit recommendation engine."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from app.api.schemas.fit_recommendations import (
    InlineGarmentVariant,
    RecommendationCode,
    RegionalFitState,
    RegionFitResponse,
)
from app.models.domain import (
    FitPreferenceType,
    GarmentCategory,
    MeasurementSource,
)

LENGTH_REGIONS = {"length", "sleeve", "inseam", "outseam", "rise"}
TIGHT_STATES = {
    RegionalFitState.VERY_TIGHT,
    RegionalFitState.TIGHT,
    RegionalFitState.SLIGHTLY_TIGHT,
}
POSITIVE_STATES = {
    RegionalFitState.GOOD,
    RegionalFitState.COMFORTABLE,
    RegionalFitState.SLIGHTLY_RELAXED,
}
UNKNOWN_PENALTY = 12.0


@dataclass(frozen=True)
class FitRuleSet:
    """Parsed fit rules loaded from configs/fit_rules.yaml."""

    version: str
    ease_allowance_cm: dict[str, dict[str, dict[str, float]]]
    priority_regions: dict[str, list[str]]
    required_regions: dict[str, list[str]]
    critical_regions: dict[str, list[str]]


@dataclass(frozen=True)
class FitInput:
    """Normalized body data used by the deterministic engine."""

    source: MeasurementSource
    measurements: dict[str, float | None]
    default_fit: FitPreferenceType
    category_preferences: dict[str, FitPreferenceType] | None = None


@dataclass(frozen=True)
class VariantInput:
    """Normalized garment variant data used by the deterministic engine."""

    variant_id: str
    label_size: str
    fit_type: FitPreferenceType
    fabric_stretch: str
    measurements: dict[str, float | None]
    verification_status: str
    version: int | None = None


@dataclass(frozen=True)
class VariantAssessment:
    """Scored result for one variant."""

    variant_id: str
    label_size: str
    score: float
    expected_fit: str
    violates_critical_region: bool
    regions: dict[str, RegionFitResponse]
    reasons: list[str]


def _config_path() -> Path:
    return Path(__file__).resolve().parents[2] / "configs" / "fit_rules.yaml"


@lru_cache(maxsize=1)
def load_fit_rules() -> FitRuleSet:
    """Load and parse versioned recommendation rules."""
    with _config_path().open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        msg = "fit_rules.yaml must contain a mapping"
        raise ValueError(msg)

    return FitRuleSet(
        version=str(data.get("version", "unknown")),
        ease_allowance_cm=_nested_float_map(data.get("ease_allowance_cm", {})),
        priority_regions=_nested_list_map(data.get("priority_regions", {})),
        required_regions=_nested_list_map(data.get("required_regions", {})),
        critical_regions=_nested_list_map(data.get("critical_regions", {})),
    )


def _nested_float_map(raw: Any) -> dict[str, dict[str, dict[str, float]]]:
    if not isinstance(raw, dict):
        return {}
    parsed: dict[str, dict[str, dict[str, float]]] = {}
    for category, fit_map in raw.items():
        if not isinstance(fit_map, dict):
            continue
        parsed[str(category)] = {}
        for fit, region_map in fit_map.items():
            if not isinstance(region_map, dict):
                continue
            parsed[str(category)][str(fit)] = {
                str(region): float(value)
                for region, value in region_map.items()
                if isinstance(value, int | float)
            }
    return parsed


def _nested_list_map(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    return {
        str(category): [str(region) for region in regions]
        for category, regions in raw.items()
        if isinstance(regions, list)
    }


def inline_variant_to_input(variant: InlineGarmentVariant) -> VariantInput:
    """Convert inline API schema to engine input."""
    return VariantInput(
        variant_id=variant.variant_id,
        label_size=variant.label_size,
        fit_type=variant.fit_type,
        fabric_stretch=variant.fabric_stretch.value,
        measurements=variant.measurements.model_dump(),
        verification_status=variant.verification_status,
        version=variant.version,
    )


class FitRecommendationEngine:
    """Rules-based and explainable fit recommender."""

    def __init__(self, rules: FitRuleSet | None = None) -> None:
        self.rules = rules or load_fit_rules()

    def recommend(
        self,
        *,
        category: GarmentCategory,
        fit: FitInput,
        variants: list[VariantInput],
        requested_fit: FitPreferenceType | None = None,
    ) -> dict[str, Any]:
        """Return a deterministic recommendation dictionary matching API response fields."""
        fit_preference = self._resolve_fit_preference(category, fit, requested_fit)
        priority_regions = self.rules.priority_regions.get(category.value, [])
        required_regions = self.rules.required_regions.get(category.value, [])
        critical_regions = set(self.rules.critical_regions.get(category.value, []))
        missing_warnings = self._missing_data_warnings(
            category=category,
            fit=fit,
            variants=variants,
            priority_regions=priority_regions,
            required_regions=required_regions,
        )

        missing_required = [
            warning for warning in missing_warnings if warning.startswith("Required ")
        ]
        if missing_required:
            return self._no_compatible_response(
                confidence=self._confidence(
                    fit=fit,
                    variants=variants,
                    completeness=0.0,
                    average_distance=UNKNOWN_PENALTY,
                    critical_agreement=0.0,
                    violates_critical=True,
                ),
                reasons=[
                    "NO_COMPATIBLE_SIZE: required customer or garment measurements are missing.",
                    *missing_required,
                ],
                missing_warnings=missing_warnings,
                alternatives=[],
            )

        assessments = [
            self._assess_variant(
                category=category,
                variant=variant,
                fit=fit,
                fit_preference=fit_preference,
                priority_regions=priority_regions,
                required_regions=set(required_regions),
                critical_regions=critical_regions,
            )
            for variant in variants
        ]
        ranked = sorted(assessments, key=lambda item: (item.violates_critical_region, item.score))
        alternatives = [
            self._alternative_payload(rank=idx + 1, assessment=assessment)
            for idx, assessment in enumerate(ranked)
        ]
        compatible = [
            assessment for assessment in ranked if not assessment.violates_critical_region
        ]

        if not compatible:
            return self._no_compatible_response(
                confidence=self._confidence(
                    fit=fit,
                    variants=variants,
                    completeness=self._measurement_completeness(priority_regions, fit, variants),
                    average_distance=ranked[0].score if ranked else UNKNOWN_PENALTY,
                    critical_agreement=0.0,
                    violates_critical=True,
                ),
                reasons=[
                    "NO_COMPATIBLE_SIZE: every available size is too tight in a critical region."
                ],
                missing_warnings=missing_warnings,
                alternatives=alternatives,
            )

        recommended = compatible[0]
        average_distance = recommended.score / max(1, len(recommended.regions))
        critical_agreement = self._critical_agreement(recommended, critical_regions)
        confidence = self._confidence(
            fit=fit,
            variants=variants,
            completeness=self._measurement_completeness(priority_regions, fit, variants),
            average_distance=average_distance,
            critical_agreement=critical_agreement,
            violates_critical=recommended.violates_critical_region,
        )
        return {
            "code": RecommendationCode.RECOMMENDED,
            "recommendedVariant": recommended.variant_id,
            "recommendedLabelSize": recommended.label_size,
            "confidence": confidence,
            "confidenceNote": (
                "Confidence is a rules-based fit quality signal, not medical or scientific "
                "certainty."
            ),
            "expectedFit": recommended.expected_fit,
            "rankedAlternatives": alternatives,
            "perRegionStatus": recommended.regions,
            "measurementDifferences": self._measurement_differences(recommended),
            "reasons": [
                f"Recommended {recommended.label_size} because it is closest to the "
                f"{fit_preference.value} target ease without a critical tight-region violation.",
                *recommended.reasons,
            ],
            "missingDataWarnings": missing_warnings,
            "ruleVersion": self.rules.version,
        }

    def _resolve_fit_preference(
        self,
        category: GarmentCategory,
        fit: FitInput,
        requested_fit: FitPreferenceType | None,
    ) -> FitPreferenceType:
        if requested_fit:
            return requested_fit
        if fit.category_preferences and category.value in fit.category_preferences:
            return FitPreferenceType(fit.category_preferences[category.value])
        return fit.default_fit

    def _assess_variant(
        self,
        *,
        category: GarmentCategory,
        variant: VariantInput,
        fit: FitInput,
        fit_preference: FitPreferenceType,
        priority_regions: list[str],
        required_regions: set[str],
        critical_regions: set[str],
    ) -> VariantAssessment:
        regions: dict[str, RegionFitResponse] = {}
        reasons: list[str] = []
        score = 0.0
        violates_critical = False
        for index, region in enumerate(priority_regions):
            ease = self._ease(category, fit_preference, region)
            body_value = self._body_measurement(fit.measurements, region)
            garment_value = self._garment_measurement(variant.measurements, region)
            weight = float(len(priority_regions) - index)

            if body_value is None or garment_value is None:
                if region in required_regions and garment_value is None:
                    violates_critical = True
                    reasons.append(
                        f"{region} is required but missing for variant {variant.variant_id}."
                    )
                regions[region] = RegionFitResponse(
                    status=RegionalFitState.UNKNOWN,
                    reason=f"{region} cannot be scored because measurement data is missing.",
                )
                score += UNKNOWN_PENALTY * weight
                continue

            target = round(body_value + ease, 2)
            difference = round(garment_value - target, 2)
            status = self._status_for_difference(region, difference)
            if region in critical_regions and status in TIGHT_STATES:
                violates_critical = True

            regions[region] = RegionFitResponse(
                status=status,
                body_measurement=body_value,
                preferred_ease=ease,
                target_garment_measurement=target,
                garment_measurement=garment_value,
                difference=difference,
                reason=self._region_reason(region, status, difference),
            )
            score += self._score_difference(status, difference) * weight

        if violates_critical:
            reasons.append("At least one critical region is too tight.")
        reasons.extend(self._top_region_reasons(regions))
        return VariantAssessment(
            variant_id=variant.variant_id,
            label_size=variant.label_size,
            score=round(score, 4),
            expected_fit=self._expected_fit(regions),
            violates_critical_region=violates_critical,
            regions=regions,
            reasons=reasons,
        )

    def _ease(
        self, category: GarmentCategory, fit_preference: FitPreferenceType, region: str
    ) -> float:
        category_rules = self.rules.ease_allowance_cm.get(category.value, {})
        fit_rules = category_rules.get(fit_preference.value) or category_rules.get("REGULAR", {})
        return fit_rules.get(region, 0.0)

    def _body_measurement(self, measurements: dict[str, float | None], region: str) -> float | None:
        body_key = {
            "chest_or_bust": "chest",
            "bust": "chest",
            "collar": "neck",
        }.get(region, region)
        return measurements.get(body_key)

    def _garment_measurement(
        self, measurements: dict[str, float | None], region: str
    ) -> float | None:
        garment_key = {
            "chest_or_bust": "chest",
            "bust": "chest",
        }.get(region, region)
        return measurements.get(garment_key)

    def _status_for_difference(self, region: str, difference: float) -> RegionalFitState:
        if region in LENGTH_REGIONS:
            if difference <= -3.0:
                return RegionalFitState.TOO_SHORT
            if difference < -0.5:
                return RegionalFitState.SLIGHTLY_SHORT
            if difference <= 1.5:
                return RegionalFitState.GOOD
            if difference <= 4.0:
                return RegionalFitState.SLIGHTLY_LONG
            return RegionalFitState.TOO_LONG

        if difference <= -4.0:
            return RegionalFitState.VERY_TIGHT
        if difference <= -2.0:
            return RegionalFitState.TIGHT
        if difference < 0.0:
            return RegionalFitState.SLIGHTLY_TIGHT
        if difference <= 2.0:
            return RegionalFitState.GOOD
        if difference <= 5.0:
            return RegionalFitState.COMFORTABLE
        if difference <= 8.0:
            return RegionalFitState.SLIGHTLY_RELAXED
        if difference <= 12.0:
            return RegionalFitState.RELAXED
        return RegionalFitState.TOO_LOOSE

    def _score_difference(self, status: RegionalFitState, difference: float) -> float:
        if status == RegionalFitState.UNKNOWN:
            return UNKNOWN_PENALTY
        penalty = abs(difference)
        if status in {RegionalFitState.VERY_TIGHT, RegionalFitState.TOO_SHORT}:
            return penalty + 8.0
        if status in {RegionalFitState.TIGHT, RegionalFitState.SLIGHTLY_TIGHT}:
            return penalty + 4.0
        if status in {RegionalFitState.TOO_LOOSE, RegionalFitState.TOO_LONG}:
            return penalty + 2.0
        return penalty

    def _region_reason(self, region: str, status: RegionalFitState, difference: float) -> str:
        if difference == 0:
            return f"{region} matches the target garment measurement exactly."
        direction = "above" if difference > 0 else "below"
        return f"{region} is {abs(difference):.1f} cm {direction} the target ({status.value})."

    def _top_region_reasons(self, regions: dict[str, RegionFitResponse]) -> list[str]:
        known = [
            (region, abs(response.difference))
            for region, response in regions.items()
            if response.difference is not None
        ]
        known.sort(key=lambda item: item[1], reverse=True)
        return [regions[region].reason for region, _ in known[:3]]

    def _expected_fit(self, regions: dict[str, RegionFitResponse]) -> str:
        known_statuses = [response.status for response in regions.values()]
        if any(status in TIGHT_STATES for status in known_statuses):
            return "Some regions may feel tight."
        if any(status == RegionalFitState.TOO_LOOSE for status in known_statuses):
            return "Loose fit with excess ease in at least one region."
        if any(
            status in {RegionalFitState.RELAXED, RegionalFitState.SLIGHTLY_RELAXED}
            for status in known_statuses
        ):
            return "Relaxed fit with extra room."
        return "Good fit close to the preferred ease."

    def _missing_data_warnings(
        self,
        *,
        category: GarmentCategory,
        fit: FitInput,
        variants: list[VariantInput],
        priority_regions: list[str],
        required_regions: list[str],
    ) -> list[str]:
        warnings: list[str] = []
        for region in required_regions:
            if self._body_measurement(fit.measurements, region) is None:
                warnings.append(f"Required customer measurement missing: {region}.")
            missing_variant_ids = [
                variant.variant_id
                for variant in variants
                if self._garment_measurement(variant.measurements, region) is None
            ]
            if all(
                self._garment_measurement(variant.measurements, region) is None
                for variant in variants
            ):
                warnings.append(f"Required garment measurement missing for all variants: {region}.")
            else:
                warnings.extend(
                    f"Variant {variant_id} missing required garment measurement: {region}."
                    for variant_id in missing_variant_ids
                )

        for region in priority_regions:
            if region in required_regions:
                continue
            if self._body_measurement(fit.measurements, region) is None:
                warnings.append(f"Optional customer measurement missing: {region}.")
            if all(
                self._garment_measurement(variant.measurements, region) is None
                for variant in variants
            ):
                warnings.append(f"Optional garment measurement missing for all variants: {region}.")
        if category.value not in self.rules.priority_regions:
            warnings.append(f"No configured priority rules for category: {category.value}.")
        return warnings

    def _measurement_completeness(
        self, priority_regions: list[str], fit: FitInput, variants: list[VariantInput]
    ) -> float:
        if not priority_regions:
            return 0.0
        present = 0
        total = len(priority_regions) * 2
        for region in priority_regions:
            if self._body_measurement(fit.measurements, region) is not None:
                present += 1
            if any(
                self._garment_measurement(variant.measurements, region) is not None
                for variant in variants
            ):
                present += 1
        return present / total

    def _critical_agreement(
        self, assessment: VariantAssessment, critical_regions: set[str]
    ) -> float:
        known = [
            response.status
            for region, response in assessment.regions.items()
            if region in critical_regions and response.status != RegionalFitState.UNKNOWN
        ]
        if not known:
            return 0.0
        positive = sum(1 for status in known if status in POSITIVE_STATES)
        return positive / len(known)

    def _confidence(
        self,
        *,
        fit: FitInput,
        variants: list[VariantInput],
        completeness: float,
        average_distance: float,
        critical_agreement: float,
        violates_critical: bool,
    ) -> float:
        source_score = {
            MeasurementSource.TAILOR_VERIFIED: 0.95,
            MeasurementSource.ALTERATION_VERIFIED: 0.9,
            MeasurementSource.PURCHASE_LEARNED: 0.85,
            MeasurementSource.USER_REPORTED: 0.72,
            MeasurementSource.PHOTO_ESTIMATED: 0.62,
        }.get(fit.source, 0.65)
        garment_score = self._garment_verification_score(variants)
        distance_score = max(0.0, 1.0 - min(average_distance, 10.0) / 10.0)
        violation_score = 0.25 if violates_critical else 1.0
        confidence = (
            source_score * 0.24
            + completeness * 0.20
            + garment_score * 0.18
            + distance_score * 0.18
            + critical_agreement * 0.15
            + violation_score * 0.05
        )
        return round(max(0.0, min(confidence, 0.99)), 2)

    def _garment_verification_score(self, variants: list[VariantInput]) -> float:
        if not variants:
            return 0.0
        scores = []
        for variant in variants:
            normalized = variant.verification_status.upper()
            if "TAILOR" in normalized or normalized in {"VERIFIED", "QA_VERIFIED"}:
                scores.append(0.95)
            elif "MERCHANT" in normalized or normalized == "PENDING":
                scores.append(0.72)
            elif "USER" in normalized:
                scores.append(0.55)
            else:
                scores.append(0.65)
        return sum(scores) / len(scores)

    def _alternative_payload(self, *, rank: int, assessment: VariantAssessment) -> dict[str, Any]:
        return {
            "rank": rank,
            "variantId": assessment.variant_id,
            "labelSize": assessment.label_size,
            "score": assessment.score,
            "expectedFit": assessment.expected_fit,
            "violatesCriticalRegion": assessment.violates_critical_region,
            "perRegionStatus": {
                region: response.status for region, response in assessment.regions.items()
            },
            "measurementDifferences": self._measurement_differences(assessment),
            "reasons": assessment.reasons,
        }

    def _measurement_differences(self, assessment: VariantAssessment) -> dict[str, float | None]:
        return {region: response.difference for region, response in assessment.regions.items()}

    def _no_compatible_response(
        self,
        *,
        confidence: float,
        reasons: list[str],
        missing_warnings: list[str],
        alternatives: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "code": RecommendationCode.NO_COMPATIBLE_SIZE,
            "recommendedVariant": None,
            "recommendedLabelSize": None,
            "confidence": confidence,
            "confidenceNote": (
                "Confidence is a rules-based fit quality signal, not medical or scientific "
                "certainty."
            ),
            "expectedFit": "No compatible size could be recommended.",
            "rankedAlternatives": alternatives,
            "perRegionStatus": {},
            "measurementDifferences": {},
            "reasons": reasons,
            "missingDataWarnings": missing_warnings,
            "ruleVersion": self.rules.version,
        }

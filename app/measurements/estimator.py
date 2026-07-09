"""Still-image body measurement estimator interface and geometric PoC."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.api.schemas.body_measurements import MeasurementQuality
from app.core.errors import AppError
from app.validation.image_loader import decode_image_bytes, image_dimensions

try:
    import cv2
except ImportError as exc:  # pragma: no cover
    msg = "opencv-python-headless is required for body measurement estimation"
    raise RuntimeError(msg) from exc

MODEL_VERSION = "geometric-body-poc-v0.1"
MEASUREMENT_SOURCE = "GEOMETRIC_STILL_IMAGE_POC"
DISCLAIMER = (
    "Still-image body measurements are research-grade estimates and may require tailor "
    "verification. They are not a tailor-accuracy guarantee."
)
MEASUREMENT_NAMES = (
    "height",
    "shoulder",
    "chest_or_bust",
    "waist",
    "hip",
    "neck",
    "sleeve",
    "arm_length",
    "inseam",
    "outseam",
    "thigh",
)


class BodyMeasurementModelUnavailableError(AppError):
    def __init__(self, message: str = "Body measurement estimator is unavailable.") -> None:
        super().__init__(
            code="BODY_MEASUREMENT_MODEL_UNAVAILABLE",
            message=message,
            status_code=503,
        )


class BodyMeasurementInputError(AppError):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(code=code, message=message, status_code=400, details=details)


@dataclass(frozen=True)
class ImageInput:
    """Decoded image input metadata for measurement estimation."""

    data: bytes
    filename: str
    content_type: str


@dataclass(frozen=True)
class MeasurementEstimate:
    """One measurement estimate with uncertainty metadata."""

    value: float
    confidence: float
    lower_bound: float
    upper_bound: float
    source: str
    model_version: str


@dataclass(frozen=True)
class MeasurementResult:
    """Full measurement result returned by an estimator."""

    measurements: dict[str, MeasurementEstimate]
    quality: MeasurementQuality
    failure_rate: float
    warnings: list[str]
    disclaimer: str
    model_version: str


@dataclass(frozen=True)
class SilhouetteFeatures:
    """Silhouette and approximate pose features extracted from one image."""

    width_px: int
    height_px: int
    bbox: tuple[int, int, int, int]
    area_ratio: float
    shoulder_width_px: float
    chest_width_px: float
    waist_width_px: float
    hip_width_px: float
    neck_width_px: float
    thigh_width_px: float
    quality_score: float


class BodyMeasurementEstimator(ABC):
    """Interface for still-image body measurement estimators."""

    @abstractmethod
    async def estimate(
        self,
        front_image: ImageInput,
        side_image: ImageInput,
        verified_height_cm: float,
    ) -> MeasurementResult:
        """Estimate body measurements from front/side still images and verified height."""


class GeometricBodyMeasurementEstimator(BodyMeasurementEstimator):
    """Research-grade geometric estimator using thresholded silhouettes."""

    def __init__(self, available: bool = True) -> None:
        self.available = available
        self.model_version = MODEL_VERSION

    async def estimate(
        self,
        front_image: ImageInput,
        side_image: ImageInput,
        verified_height_cm: float,
    ) -> MeasurementResult:
        """Run the PoC pipeline and return uncertainty-bounded estimates."""
        if not self.available:
            raise BodyMeasurementModelUnavailableError()
        if verified_height_cm <= 0:
            raise BodyMeasurementInputError(
                code="VERIFIED_HEIGHT_REQUIRED",
                message="verifiedHeightCm must be greater than zero.",
            )

        front = self._validate_and_decode(front_image, "front")
        side = self._validate_and_decode(side_image, "side")
        front_features = self._extract_features(front, "front")
        side_features = self._extract_features(side, "side")
        self._validate_pair(front_features, side_features)

        cm_per_px = verified_height_cm / front_features.height_px
        quality_score = min(front_features.quality_score, side_features.quality_score)
        quality = self._quality_bucket(quality_score)
        warnings = self._warnings(quality, front_features, side_features)
        estimates = self._estimate_measurements(
            verified_height_cm=verified_height_cm,
            cm_per_px=cm_per_px,
            front=front_features,
            side=side_features,
            quality_score=quality_score,
        )
        missing = [name for name in MEASUREMENT_NAMES if name not in estimates]
        return MeasurementResult(
            measurements=estimates,
            quality=quality,
            failure_rate=round(len(missing) / len(MEASUREMENT_NAMES), 4),
            warnings=warnings,
            disclaimer=DISCLAIMER,
            model_version=self.model_version,
        )

    def _validate_and_decode(self, image: ImageInput, view: str) -> np.ndarray:
        try:
            decoded = decode_image_bytes(image.data)
        except ValueError as exc:
            raise BodyMeasurementInputError(
                code="MEASUREMENT_IMAGE_INVALID",
                message=f"The {view} image is not a readable image.",
            ) from exc
        width, height = image_dimensions(decoded)
        if width < 240 or height < 360:
            raise BodyMeasurementInputError(
                code="MEASUREMENT_IMAGE_TOO_SMALL",
                message=f"The {view} image resolution is too low for measurement estimation.",
                details={"width": width, "height": height},
            )
        return decoded

    def _extract_features(self, image: np.ndarray, view: str) -> SilhouetteFeatures:
        mask = self._segment_person(image)
        contour = self._largest_contour(mask)
        if contour is None:
            raise BodyMeasurementInputError(
                code="PERSON_SEGMENTATION_FAILED",
                message=f"No measurable person silhouette was found in the {view} image.",
            )

        x, y, width, height = cv2.boundingRect(contour)
        image_height, image_width = mask.shape[:2]
        if height <= 0 or width <= 0:
            raise BodyMeasurementInputError(
                code="PERSON_SEGMENTATION_FAILED",
                message=f"The {view} silhouette is invalid.",
            )
        area_ratio = float(cv2.contourArea(contour)) / float(image_width * image_height)
        body_ratio = height / image_height
        quality_score = max(0.1, min(1.0, (body_ratio - 0.28) / 0.55))
        quality_score = min(quality_score, max(0.15, area_ratio * 8.0))

        return SilhouetteFeatures(
            width_px=width,
            height_px=height,
            bbox=(x, y, width, height),
            area_ratio=area_ratio,
            shoulder_width_px=self._row_width(mask, y, height, 0.18),
            chest_width_px=self._row_width(mask, y, height, 0.28),
            waist_width_px=self._row_width(mask, y, height, 0.48),
            hip_width_px=self._row_width(mask, y, height, 0.58),
            neck_width_px=self._row_width(mask, y, height, 0.10),
            thigh_width_px=self._row_width(mask, y, height, 0.72),
            quality_score=quality_score,
        )

    def _segment_person(self, image: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        border = np.concatenate(
            [
                gray[0, :],
                gray[-1, :],
                gray[:, 0],
                gray[:, -1],
            ]
        )
        background = float(np.median(border))
        diff = cv2.absdiff(gray, np.full(gray.shape, background, dtype=np.uint8))
        _, mask = cv2.threshold(diff, 22, 255, cv2.THRESH_BINARY)
        kernel = np.ones((7, 7), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        return mask

    def _largest_contour(self, mask: np.ndarray) -> np.ndarray | None:
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return None
        return max(contours, key=cv2.contourArea)

    def _row_width(self, mask: np.ndarray, y: int, height: int, ratio: float) -> float:
        row_index = min(mask.shape[0] - 1, max(0, int(y + height * ratio)))
        xs = np.where(mask[row_index] > 0)[0]
        if len(xs) == 0:
            return 0.0
        return float(xs.max() - xs.min() + 1)

    def _validate_pair(self, front: SilhouetteFeatures, side: SilhouetteFeatures) -> None:
        height_delta = abs(front.height_px - side.height_px) / max(front.height_px, side.height_px)
        if height_delta > 0.16:
            raise BodyMeasurementInputError(
                code="DIFFERENT_PEOPLE_DETECTED",
                message="Front and side images appear to show different body scale.",
                details={"heightDeltaRatio": round(height_delta, 4)},
            )
        if side.width_px >= front.width_px * 0.88:
            raise BodyMeasurementInputError(
                code="POSE_MISMATCH",
                message="Side image does not appear sufficiently side-facing.",
                details={"frontWidthPx": front.width_px, "sideWidthPx": side.width_px},
            )

    def _estimate_measurements(
        self,
        *,
        verified_height_cm: float,
        cm_per_px: float,
        front: SilhouetteFeatures,
        side: SilhouetteFeatures,
        quality_score: float,
    ) -> dict[str, MeasurementEstimate]:
        def front_width(px: float) -> float:
            return px * cm_per_px

        def depth(px: float) -> float:
            return px * cm_per_px

        chest = self._ellipse_circumference(
            front_width(front.chest_width_px), depth(side.chest_width_px)
        )
        waist = self._ellipse_circumference(
            front_width(front.waist_width_px), depth(side.waist_width_px)
        )
        hip = self._ellipse_circumference(front_width(front.hip_width_px), depth(side.hip_width_px))
        shoulder = front_width(front.shoulder_width_px)
        outseam = verified_height_cm * 0.59
        inseam = verified_height_cm * 0.455
        raw_values = {
            "height": verified_height_cm,
            "shoulder": shoulder,
            "chest_or_bust": chest,
            "waist": waist,
            "hip": hip,
            "neck": max(28.0, front_width(front.neck_width_px) * 1.85),
            "sleeve": verified_height_cm * 0.345,
            "arm_length": verified_height_cm * 0.44,
            "inseam": inseam,
            "outseam": outseam,
            "thigh": self._ellipse_circumference(
                front_width(front.thigh_width_px),
                depth(side.thigh_width_px),
            ),
        }
        return {
            name: self._with_uncertainty(name, value, quality_score)
            for name, value in raw_values.items()
        }

    def _ellipse_circumference(self, width_cm: float, depth_cm: float) -> float:
        # Ramanujan approximation with conservative PoC scaling for soft-body circumference.
        a = max(width_cm, 1.0) / 2
        b = max(depth_cm, 1.0) / 2
        circumference = np.pi * (3 * (a + b) - np.sqrt((3 * a + b) * (a + 3 * b)))
        return float(circumference * 0.92)

    def _with_uncertainty(
        self, name: str, value: float, quality_score: float
    ) -> MeasurementEstimate:
        confidence = round(max(0.25, min(0.84, quality_score * 0.78)), 2)
        interval = max(2.0, value * (0.06 + (1.0 - quality_score) * 0.10))
        if name == "height":
            confidence = 0.99
            interval = 0.0
        return MeasurementEstimate(
            value=round(value, 1),
            confidence=confidence,
            lower_bound=round(value - interval, 1),
            upper_bound=round(value + interval, 1),
            source=MEASUREMENT_SOURCE,
            model_version=self.model_version,
        )

    def _quality_bucket(self, quality_score: float) -> MeasurementQuality:
        if quality_score >= 0.72:
            return MeasurementQuality.HIGH
        if quality_score >= 0.45:
            return MeasurementQuality.MEDIUM
        return MeasurementQuality.LOW

    def _warnings(
        self,
        quality: MeasurementQuality,
        front: SilhouetteFeatures,
        side: SilhouetteFeatures,
    ) -> list[str]:
        warnings: list[str] = []
        if quality == MeasurementQuality.LOW:
            warnings.append("Input quality is low; estimates should be tailor-verified.")
        if front.area_ratio < 0.08 or side.area_ratio < 0.04:
            warnings.append("Detected silhouette occupies a small portion of the image.")
        warnings.append("PoC uses geometric approximations, not tailor-grade measurement.")
        return warnings

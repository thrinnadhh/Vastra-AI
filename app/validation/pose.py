"""MediaPipe pose estimation wrapper."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from app.core.errors import AppError

if TYPE_CHECKING:
    from mediapipe.tasks.python.vision.pose_landmarker import PoseLandmarkerResult

POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)

POSE_MODEL_SHA256 = "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"


class PoseModelUnavailableError(AppError):
    def __init__(self, message: str = "Pose estimation model is unavailable.") -> None:
        super().__init__(
            code="POSE_MODEL_UNAVAILABLE",
            message=message,
            status_code=503,
        )


# MediaPipe pose landmark indices
NOSE = 0
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
LEFT_ELBOW = 13
RIGHT_ELBOW = 14
LEFT_WRIST = 15
RIGHT_WRIST = 16
LEFT_HIP = 23
RIGHT_HIP = 24
LEFT_ANKLE = 27
RIGHT_ANKLE = 28


@dataclass(frozen=True)
class PoseLandmark:
    x: float
    y: float
    visibility: float


@dataclass(frozen=True)
class PoseDetection:
    landmarks: tuple[PoseLandmark, ...]
    pose_count: int


class PoseEstimator:
    """Lazy-loaded MediaPipe pose landmarker."""

    def __init__(self, model_path: Path | None = None) -> None:
        self._model_path = model_path or _default_model_path()
        self._landmarker: object | None = None

    def _ensure_model(self) -> Path:
        if not self._model_path.exists():
            raise PoseModelUnavailableError("Pose estimation model file is missing.")

        # Compute SHA-256 checksum
        sha256 = hashlib.sha256()
        try:
            with open(self._model_path, "rb") as f:
                while chunk := f.read(8192):
                    sha256.update(chunk)
        except Exception as exc:
            raise PoseModelUnavailableError("Failed to read pose estimation model file.") from exc

        if sha256.hexdigest() != POSE_MODEL_SHA256:
            raise PoseModelUnavailableError("Pose estimation model checksum mismatch.")

        return self._model_path

    def _get_landmarker(self) -> object:
        if self._landmarker is None:
            from mediapipe.tasks.python import BaseOptions, vision
            from mediapipe.tasks.python.vision.core import vision_task_running_mode

            model_path = self._ensure_model()
            options = vision.PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=str(model_path)),
                running_mode=vision_task_running_mode.VisionTaskRunningMode.IMAGE,
                num_poses=2,
                min_pose_detection_confidence=0.5,
                min_pose_presence_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._landmarker = vision.PoseLandmarker.create_from_options(options)
        return self._landmarker

    def detect(self, image: np.ndarray) -> PoseDetection | None:
        """Detect pose landmarks in a BGR image."""
        import mediapipe as mp

        rgb = image[:, :, ::-1]
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        landmarker = self._get_landmarker()
        result: PoseLandmarkerResult = landmarker.detect(mp_image)  # type: ignore[attr-defined]

        if not result.pose_landmarks:
            return None

        pose_count = len(result.pose_landmarks)
        primary = result.pose_landmarks[0]
        landmarks = tuple(PoseLandmark(x=lm.x, y=lm.y, visibility=lm.visibility) for lm in primary)
        return PoseDetection(landmarks=landmarks, pose_count=pose_count)


def _default_model_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "models" / "pose_landmarker_lite.task"


@lru_cache(maxsize=1)
def get_pose_estimator() -> PoseEstimator:
    return PoseEstimator()


def landmark_visible(landmark: PoseLandmark, min_visibility: float) -> bool:
    return landmark.visibility >= min_visibility


def landmark_y(landmark: PoseLandmark) -> float:
    return landmark.y

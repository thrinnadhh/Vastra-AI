"""MediaPipe pose estimation wrapper."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.request import urlretrieve

import numpy as np

if TYPE_CHECKING:
    from mediapipe.tasks.python.vision.pose_landmarker import PoseLandmarkerResult

POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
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
        if self._model_path.exists():
            return self._model_path
        self._model_path.parent.mkdir(parents=True, exist_ok=True)
        urlretrieve(POSE_MODEL_URL, self._model_path)  # noqa: S310
        return self._model_path

    def _get_landmarker(self) -> object:
        if self._landmarker is None:
            import mediapipe as mp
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
        result: PoseLandmarkerResult = landmarker.detect(mp_image)  # type: ignore[attr-defined, union-attr]

        if not result.pose_landmarks:
            return None

        pose_count = len(result.pose_landmarks)
        primary = result.pose_landmarks[0]
        landmarks = tuple(
            PoseLandmark(x=lm.x, y=lm.y, visibility=lm.visibility) for lm in primary
        )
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

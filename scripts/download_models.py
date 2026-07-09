"""Download required ML models and verify their checksums."""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

POSE_MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)
POSE_MODEL_SHA256 = "59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a"


def download_pose_model() -> None:
    base_dir = Path(__file__).resolve().parents[1]
    dest_path = base_dir / "data" / "models" / "pose_landmarker_lite.task"
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Checking pose model at {dest_path}...")
    if dest_path.exists():
        # Check hash
        sha256 = hashlib.sha256()
        with open(dest_path, "rb") as f:
            while chunk := f.read(8192):
                sha256.update(chunk)
        if sha256.hexdigest() == POSE_MODEL_SHA256:
            print("Pose model already exists and is valid. Skipping download.")
            return
        print("Pose model exists but has incorrect checksum. Re-downloading...")

    print(f"Downloading pose model from {POSE_MODEL_URL}...")
    try:
        urllib.request.urlretrieve(POSE_MODEL_URL, dest_path)  # noqa: S310
    except Exception as exc:
        print(f"Error downloading pose model: {exc}")
        raise SystemExit(1) from exc

    # Verify checksum
    sha256 = hashlib.sha256()
    with open(dest_path, "rb") as f:
        while chunk := f.read(8192):
            sha256.update(chunk)
    if sha256.hexdigest() != POSE_MODEL_SHA256:
        print("Downloaded pose model has incorrect checksum!")
        dest_path.unlink(missing_ok=True)
        raise SystemExit(1)

    print("Pose model downloaded and verified successfully.")


if __name__ == "__main__":
    download_pose_model()

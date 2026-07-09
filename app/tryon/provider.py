"""Virtual try-on provider abstraction and implementations."""

from __future__ import annotations

import io
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Literal

from PIL import Image, ImageDraw

from app.models.domain import GarmentCategory

# Mapping from GarmentCategory to 2D VTON categories
CATEGORY_MAPPING: dict[GarmentCategory | str, Literal["TOP", "BOTTOM", "ONE_PIECE"]] = {
    GarmentCategory.MEN_SHIRT: "TOP",
    GarmentCategory.TSHIRT: "TOP",
    GarmentCategory.MEN_KURTA: "TOP",
    GarmentCategory.WOMEN_KURTI: "TOP",
    GarmentCategory.SIMPLE_DRESS: "ONE_PIECE",
    GarmentCategory.TROUSERS: "BOTTOM",
    GarmentCategory.JEANS: "BOTTOM",
    "MEN_SHIRT": "TOP",
    "TSHIRT": "TOP",
    "MEN_KURTA": "TOP",
    "WOMEN_KURTI": "TOP",
    "SIMPLE_DRESS": "ONE_PIECE",
    "TROUSERS": "BOTTOM",
    "JEANS": "BOTTOM",
}


@dataclass(frozen=True)
class TryOnRequest:
    customer_image_bytes: bytes
    garment_image_bytes: bytes
    category: Literal["TOP", "BOTTOM", "ONE_PIECE"]
    product_id: str
    variant_id: str


@dataclass(frozen=True)
class TryOnResult:
    generated_image_bytes: bytes
    provider: str
    model_version: str
    latency_ms: int
    quality_score: float
    warnings: list[str]


class VirtualTryOnProvider(ABC):
    """Abstract base class for all Virtual Try-On providers."""

    @abstractmethod
    async def generate(self, request: TryOnRequest) -> TryOnResult:
        """Perform virtual try-on image generation."""
        pass


class SelfHostedVirtualTryOnProvider(VirtualTryOnProvider):
    """Self-hosted virtual try-on using FASHN VTON v1.5 model."""

    _model: Any | None = None  # Class-level model storage to ensure it loads once

    def __init__(
        self,
        model_version: str = "fashn-vton-v1.5",
        device: str = "cuda",
        mock_mode: bool = True,
    ) -> None:
        self.model_version = model_version
        self.device = device
        self.mock_mode = mock_mode

    def load_model_if_needed(self) -> None:
        """Load the model weights once."""
        if SelfHostedVirtualTryOnProvider._model is not None:
            return

        if self.mock_mode:
            # Simulate loading model weights once
            SelfHostedVirtualTryOnProvider._model = "MOCK_WEIGHTS"
            return

        # Real PyTorch/Diffusers model weight loading
        try:
            import sys

            _ = sys.modules.get("torch")
            # In a real environment, we'd load the diffusion model here
            SelfHostedVirtualTryOnProvider._model = "REAL_WEIGHTS"
        except Exception as e:
            raise RuntimeError("PyTorch is required for self-hosted GPU worker.") from e

    async def generate(self, request: TryOnRequest) -> TryOnResult:
        start_time = time.perf_counter()

        # Ensure model is loaded once
        self.load_model_if_needed()

        if self.mock_mode:
            # Mock image inference using Pillow:
            try:
                cust_img = Image.open(io.BytesIO(request.customer_image_bytes))
                garm_img = Image.open(io.BytesIO(request.garment_image_bytes))
            except Exception as e:
                raise ValueError(f"Invalid image inputs: {str(e)}") from e

            # Create composite preview
            out_img = Image.new("RGB", (800, 600), color=(240, 240, 240))
            cust_img.thumbnail((380, 500))
            garm_img.thumbnail((380, 500))
            out_img.paste(cust_img, (10, 50))
            out_img.paste(garm_img, (410, 50))

            # Draw "TRY ON PREVIEW" banner
            draw = ImageDraw.Draw(out_img)
            draw.text((20, 20), f"TRY-ON PREVIEW ({request.category})", fill=(0, 0, 0))

            buffer = io.BytesIO()
            out_img.save(buffer, format="JPEG")
            generated_bytes = buffer.getvalue()

            latency_ms = int((time.perf_counter() - start_time) * 1000)

            return TryOnResult(
                generated_image_bytes=generated_bytes,
                provider="self_hosted",
                model_version=self.model_version,
                latency_ms=latency_ms,
                quality_score=0.95,
                warnings=[],
            )

        # Real PyTorch inference (stubbed for non-GPU or testing)
        raise NotImplementedError("Real GPU inference not implemented without device environment.")


class ExternalApiVirtualTryOnProvider(VirtualTryOnProvider):
    """External API based Virtual Try-On provider."""

    async def generate(self, request: TryOnRequest) -> TryOnResult:
        raise NotImplementedError("External API provider is not configured.")


class FallbackVirtualTryOnProvider(VirtualTryOnProvider):
    """Fallback Virtual Try-On provider wrapper."""

    def __init__(self, primary: VirtualTryOnProvider, secondary: VirtualTryOnProvider) -> None:
        self.primary = primary
        self.secondary = secondary

    async def generate(self, request: TryOnRequest) -> TryOnResult:
        try:
            return await self.primary.generate(request)
        except Exception:
            return await self.secondary.generate(request)

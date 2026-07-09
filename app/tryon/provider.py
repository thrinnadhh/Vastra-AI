"""Virtual try-on provider abstraction — Milestone 5."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models.domain import TryOnCategory


@dataclass(frozen=True)
class TryOnRequest:
    customer_image_uri: str
    garment_image_uri: str
    category: TryOnCategory
    product_id: str
    variant_id: str


@dataclass(frozen=True)
class TryOnResult:
    output_image_uri: str
    provider: str
    model_version: str
    latency_ms: int
    quality_score: float


class VirtualTryOnProvider(ABC):
    @abstractmethod
    async def generate(self, request: TryOnRequest) -> TryOnResult:
        raise NotImplementedError

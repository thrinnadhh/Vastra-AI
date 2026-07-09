"""Shared validation types and configuration loading."""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    message: str


@dataclass
class CustomerValidationResult:
    valid: bool
    quality_score: float
    errors: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)


@dataclass
class GarmentValidationResult:
    valid: bool
    quality_score: float
    detected_category: str | None = None
    errors: list[ValidationIssue] = field(default_factory=list)
    warnings: list[ValidationIssue] = field(default_factory=list)


def _config_path() -> Path:
    return Path(__file__).resolve().parents[2] / "configs" / "validation.yaml"


@lru_cache(maxsize=1)
def load_validation_config() -> dict[str, Any]:
    with _config_path().open(encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    if not isinstance(data, dict):
        msg = "validation.yaml must contain a mapping"
        raise ValueError(msg)
    return data


def get_customer_rules() -> dict[str, Any]:
    config = load_validation_config()
    rules = config.get("customer", {})
    return rules if isinstance(rules, dict) else {}


def get_garment_rules() -> dict[str, Any]:
    config = load_validation_config()
    rules = config.get("garment", {})
    return rules if isinstance(rules, dict) else {}

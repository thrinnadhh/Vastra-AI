"""GPU smoke tests — skipped without CUDA hardware."""

import pytest

pytestmark = pytest.mark.skip(reason="GPU smoke tests require CUDA hardware — Milestone 5")

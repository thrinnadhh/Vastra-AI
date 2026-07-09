"""Prometheus-compatible metrics."""

from __future__ import annotations

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUEST_COUNT = Counter(
    "vastra_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

REQUEST_LATENCY = Histogram(
    "vastra_http_request_duration_seconds",
    "HTTP request latency",
    ["method", "endpoint"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

HEALTH_CHECK_COUNT = Counter(
    "vastra_health_checks_total",
    "Health check invocations",
    ["check", "status"],
)


def metrics_response() -> tuple[bytes, str]:
    """Return Prometheus metrics payload."""
    return generate_latest(), CONTENT_TYPE_LATEST

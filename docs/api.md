# API Reference

> Full API documentation is available via OpenAPI at `/docs` when the service is running.

Milestone 1 exposes:

- `GET /health` — Liveness probe
- `GET /ready` — Readiness probe (PostgreSQL + Redis)
- `GET /metrics` — Prometheus metrics

Versioned endpoints under `/v1` will be added in subsequent milestones.

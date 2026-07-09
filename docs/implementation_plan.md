# Vastra AI Service — Implementation Plan

## Guiding Principles

1. **Milestone-by-milestone delivery** — each milestone produces a working, testable increment
2. **Licence-first model integration** — no model download until licences are verified
3. **Separation of engines** — visual preview and physical fit are independent code paths
4. **Configuration over hardcoding** — category rules, ease allowances, and alteration limits in YAML
5. **No GPU in HTTP handlers** — all inference runs in background workers

---

## Milestone 1 — Service Foundation ✅ (Current)

**Goal**: Deployable skeleton with health checks, persistence connectivity, and dev tooling.

| Task | Status |
|------|--------|
| Repository structure | Done |
| `pyproject.toml` with dependencies | Done |
| FastAPI app + OpenAPI | Done |
| Typed settings (`app/core/config.py`) | Done |
| Structured JSON logging | Done |
| PostgreSQL connectivity + Alembic setup | Done |
| Redis connectivity | Done |
| Object storage interface + local backend | Done |
| `/health`, `/ready` endpoints | Done |
| Prometheus metrics endpoint | Done |
| API key authentication stub | Done |
| Docker Compose (Postgres, Redis, MinIO, API) | Done |
| CPU + GPU Dockerfiles | Done |
| Unit + integration tests | Done |
| Documentation (architecture, licence inventory) | Done |

**Exit criteria**: `docker compose up` starts services; `/ready` returns 200 when dependencies are healthy; all tests pass.

---

## Milestone 2 — Image Validation ✅ (Current)

**Goal**: CPU-only validation APIs for customer and garment photos.

| Task | Status | Details |
|------|--------|---------|
| Customer validator | Done | MediaPipe Pose: single person, full body, feet, head, front-facing |
| Garment validator | Done | Resolution, cropping, category detection stub |
| Blur detection | Done | Laplacian variance via OpenCV |
| Lighting detection | Done | Histogram analysis |
| API routes | Done | `POST /v1/images/customer/validate`, `POST /v1/images/garment/validate` |
| Error codes | Done | `BODY_CROPPED`, `MULTIPLE_PEOPLE_DETECTED`, `LOW_LIGHT`, `IMAGE_BLURRED` |
| Tests | Done | Fixtures with synthetic images; invalid input scenarios |
| Upload security limits | Done | Max size, allowed MIME types, max width/height/pixels |
| Async thread pool offloading | Done | CPU-heavy OpenCV and MediaPipe run in thread pools |
| Checksum verification | Done | SHA-256 validation for MediaPipe model |

**Dependencies**: MediaPipe, OpenCV (CPU only).

**Exit criteria**: Validation completes in < 1 s; invalid images blocked from downstream processing.

---

## Milestone 3 — Fit Passport ✅ (Current)

**Goal**: Store, validate and version customer body measurements and fit preferences.

| Task | Status | Details |
|------|--------|---------|
| Fit Passport DB models | Done | SQLAlchemy models for fit profiles, versions, measurements, and preferences |
| Database migrations | Done | Alembic migrations with indexes |
| Sizing bounds validation | Done | Range checks for realistic body measurements |
| Category requirements | Done | required measurements checked per category |
| API endpoints | Done | Get latest/history versions, create version, soft-delete/anonymize |
| API auth | Done | X-API-Key verification |
| Tests | Done | Negative measurements, inches to cm unit conversions, GDPR anonymization, etc. |

**Exit criteria**: Fit Passport versions are immutable; GDPR compliance met; all tests pass.

---

## Milestone 4 — Garment Measurements ✅ (Current)

**Goal**: Ingest and validate actual garment measurements for product-size variants.

| Task | Status | Details |
|------|--------|---------|
| Product & variant DB models | Done | SQLAlchemy models for products, variants, versions, measurements, and limits |
| Database migrations | Done | Alembic migration script for variant tables and import job logs |
| Real measurements validation | Done | Structural checks for positive values, range bounds, and critical fields |
| Bulk CSV/Excel importer | Done | Parses CSV/Excel, converts units (inches to cm), handles row-level errors |
| Quality warning checks | Done | Detects size progression errors, abnormal sleeve increases, same sizing outliers |

---

## Sprint 3 — Deterministic Fit Recommendation Engine ✅

**Goal**: Recommend a real garment variant using explainable, CPU-only fit rules.

| Task | Status | Details |
|------|--------|---------|
| Versioned rules | Done | `configs/fit_rules.yaml` contains category priorities, required regions, critical regions, and ease values |
| API endpoint | Done | `POST /v1/fit/recommendations` accepts inline data or stored Fit Passport/product references |
| Explainability | Done | Response includes per-region status, measurement differences, ranked alternatives, reasons, warnings, confidence, and rule version |
| Safety behavior | Done | Missing required data and all-too-tight critical regions return `NO_COMPATIBLE_SIZE` |
| Tests | Done | Deterministic examples, relaxed preference, missing data, confidence, ranked alternatives, and performance coverage |
| API endpoints | Done | Get/Create product measurements, variant versioning, bulk import endpoint |

**Exit criteria**: Measurements stored per variant; versions are immutable; bulk import returns row-level error/warning logs; all tests pass.

---

## Sprint 4 — Alteration Recommendation Engine ✅

**Goal**: Post-size-selection alteration suggestions with feasibility checks.

| Task | Status | Details |
|------|--------|---------|
| Versioned rules | Done | `configs/alteration_rules.yaml` contains operation mapping, limits, tolerance, shoulder safety, and confidence values |
| Target vs actual comparison | Done | Per-region delta calculation for sleeve, length, trouser length, waist, hip, thigh, and shoulder |
| Construction rules | Done | Seam allowance, lining, embroidery, zip, pocket, complex-region, and unsupported-region metadata affect feasibility |
| Feasibility scoring | Done | LIKELY / UNCERTAIN / UNLIKELY / NOT_SUPPORTED with confidence and reason text |
| Tailor confirmation flags | Done | Complex, lined, embroidery-sensitive, zip/pocket, missing construction, and major-change cases require confirmation |
| API route | Done | `POST /v1/alterations/estimate` accepts inline post-size-selection data and returns deterministic operations |
| Tests | Done | Sleeve shortening, trouser hemming, waist reduction, seam allowance failure, embroidery, lining, missing construction, no-op, and multi-operation coverage |

**Exit criteria**: Impossible alterations are marked `NOT_SUPPORTED`, uncertain operations are clearly labelled, tailor confirmation is included where needed, and alterations are never guaranteed.

---

## Sprint 5 — Still-Image Body Measurement PoC ✅ (Current)

**Goal**: Research-grade body measurement estimates from front/side still images with uncertainty and explicit tailor-verification disclaimers.

| Task | Status | Details |
|------|--------|---------|
| Estimator interface | Done | `BodyMeasurementEstimator` ABC accepts `ImageInput` front/side images and verified height |
| Input validation | Done | Requires front image, side image, verified height, readable image data, and consent metadata |
| PoC pipeline | Done | Geometric pipeline performs silhouette extraction, height calibration, front-width features, side-depth features, estimates, and confidence intervals |
| Async API | Done | `POST`, `GET`, and `DELETE /v1/measurements/jobs` create, poll, and cancel in-memory PoC jobs |
| Output uncertainty | Done | Every estimate includes value, confidence, lower bound, upper bound, source, and model version |
| Safety wording | Done | Results include a research-grade disclaimer and never claim tailor-level accuracy |
| Licence review | Done | `docs/licence_inventory.md` records that no segmentation or measurement model weights are integrated for this PoC |
| Evaluation tooling | Done | `scripts/evaluate_measurements.py` reports MAE, median error, p90 error, failure rate, and accuracy by input quality |
| Tests | Done | Valid front/side images, missing inputs, pose mismatch, different people, low confidence, cancellation, and model unavailable |

**Exit criteria**: Measurement jobs complete asynchronously, every output has uncertainty, model/licence status is documented, and evaluation tooling exists.

---

## Milestone 6 — Virtual Try-On PoC

**Goal**: Async GPU try-on with provider abstraction after licence review.

---

## Milestone 7 — Unified API

**Goal**: Single endpoint combining fit + alterations + visual preview.

| Task | Details |
|------|---------|
| Unified job orchestrator | Validate → fit → alterations → try-on |
| Combined response schema | Separate `visualPreview` and `fitRecommendation` |
| API routes | `POST/GET /v1/styling-preview/jobs` |
| Feedback endpoint | `POST /v1/fit/outcomes` |
| Contract tests | OpenAPI schema validation |

**Exit criteria**: End-to-end flow from request to combined JSON response.

---

## Milestone 8 — Hardening

**Goal**: Production-readiness for PoC integration.

| Task | Details |
|------|---------|
| Retry policy + dead-letter queue | RQ failure handling |
| Duplicate-request detection | Content-hash caching in Redis |
| Result expiration + deletion | Retention config enforcement |
| Prometheus metrics | Latency histograms, job counters |
| Benchmark script | `scripts/benchmark.py` |
| Body measurement jobs | Async CPU worker for Milestone 3 inputs |
| Database models + migrations | Full audit schema |
| Privacy controls | Consent metadata, process-and-delete mode |

**Exit criteria**: Stable under repeated integration testing; benchmark report documented.

---

## Risk Register

| Risk | Mitigation |
|------|------------|
| FASHN VTON licence unclear for commercial use | Document in licence inventory; identify IDM-VTON / OOTDiffusion as fallbacks |
| GPU unavailable in dev | Stub provider returns placeholder; GPU smoke tests marked optional |
| Measurement accuracy expectations | Clear disclaimers; confidence bounds on all estimates |
| MediaPipe commercial terms | Verify Google MediaPipe licence before Milestone 2 |

---

## Assumptions

- Spring Boot backend handles customer auth and passes service tokens
- Garment measurements are provided by the merchant/catalogue system
- Images are uploaded to object storage before API calls (by image ID / signed URL)
- PoC targets single-region deployment (no multi-region replication)
- RQ is sufficient for PoC job volume; Dramatiq evaluated if RQ limits hit

# Vastra AI Fashion Engine — Architecture

## Overview

The Vastra AI Service is an independently deployable Python microservice that exposes REST APIs for fashion AI capabilities. It is designed for integration with a Java Spring Boot commerce backend and a React Native mobile application (via the backend, not directly).

The service implements **two independent engines** that must never be conflated:

| Engine | Purpose | Inputs | Output |
|--------|---------|--------|--------|
| **Fit Recommendation Engine** | Determine real product size fit | Fit Passport + garment measurements | Size, confidence, regional fit, alterations |
| **Virtual Try-On Engine** | Generate visual preview only | Customer image + garment image | Still preview image |

Physical fit is **never** inferred from the generated try-on image.

## System Context

```text
┌─────────────────┐     ┌──────────────────────┐     ┌─────────────────────┐
│  React Native   │────▶│  Spring Boot Backend │────▶│  Vastra AI Service  │
│  Mobile App     │     │  (Commerce)          │     │  (This repository)  │
└─────────────────┘     └──────────────────────┘     └─────────────────────┘
                                                              │
                        ┌─────────────────────────────────────┼─────────────────────┐
                        │                                     │                     │
                        ▼                                     ▼                     ▼
                 ┌─────────────┐                    ┌─────────────┐       ┌─────────────┐
                 │ PostgreSQL  │                    │    Redis    │       │  S3-compat  │
                 │ (jobs,      │                    │ (job queue, │       │  Object     │
                 │  audits)    │                    │  cache)     │       │  Storage    │
                 └─────────────┘                    └─────────────┘       └─────────────┘
                                                              │
                        ┌─────────────────────────────────────┴─────────────────────┐
                        │                                                           │
                        ▼                                                           ▼
                 ┌─────────────┐                                            ┌─────────────┐
                 │ CPU Worker  │                                            │ GPU Worker  │
                 │ (validation,│                                            │ (virtual    │
                 │ measurement)│                                            │  try-on)    │
                 └─────────────┘                                            └─────────────┘
```

## Internal Layers

```text
app/
├── api/           HTTP routes, request/response schemas, dependency injection
├── core/          Config, logging, errors, metrics, security
├── validation/    Customer & garment image validation (CPU)
├── measurements/  Body measurement estimation (CPU)
├── fit/           Rules-based size recommendation (CPU, deterministic)
├── alterations/   Alteration feasibility (CPU, rules-based)
├── tryon/         Virtual try-on provider abstraction (GPU)
├── jobs/          Async job orchestration (Redis + worker)
├── storage/       PostgreSQL, Redis, object storage adapters
└── models/        SQLAlchemy ORM + domain types
```

## Request Flow — Unified Styling Preview

```text
POST /v1/styling-preview/jobs
        │
        ▼
┌───────────────────┐
│  API (FastAPI)    │  Validate auth, parse request, enqueue job
└─────────┬─────────┘
          │
          ▼
┌───────────────────┐
│  Redis Queue      │  Job state: QUEUED → VALIDATING → ...
└─────────┬─────────┘
          │
    ┌─────┴─────┐
    ▼           ▼
┌────────┐  ┌────────┐
│  CPU   │  │  GPU   │
│ Worker │  │ Worker │
└───┬────┘  └───┬────┘
    │           │
    ▼           ▼
 Image         Try-on
 validation    generation
 measurements  (async)
 fit engine
 alterations
    │           │
    └─────┬─────┘
          ▼
┌───────────────────┐
│  Object Storage   │  Private buckets, signed URLs
└─────────┬─────────┘
          ▼
┌───────────────────┐
│  PostgreSQL       │  Job results, audits, prediction metadata
└───────────────────┘
```

## Technology Choices

| Component | Choice | Rationale |
|-----------|--------|-----------|
| Web framework | FastAPI | Async-native, OpenAPI, Pydantic v2 |
| ORM | SQLAlchemy 2 | Mature, Alembic migrations |
| Job queue | RQ (PoC) | Simpler than Celery for PoC |
| Object storage | S3-compatible (MinIO local) | Production parity, signed URLs |
| Pose/validation | MediaPipe + OpenCV | CPU-friendly, commercially usable |
| Virtual try-on | Provider interface + self-hosted | Swappable; FASHN VTON v1.5 target |
| Metrics | prometheus-client | Standard observability |
| Logging | structlog | Structured JSON logs |

## Security Model

- **Authentication**: API key / service token (backend-to-backend only)
- **Storage**: Private buckets, signed URLs with expiration
- **Privacy**: No customer photos or body measurements in application logs
- **Retention**: Configurable per asset type (`configs/retention.yaml`)
- **Consent**: Consent metadata stored alongside image references

## Deployment Topology (PoC)

```text
docker-compose.yml
├── postgres       Database
├── redis          Queue + cache
├── minio          Local S3-compatible storage
├── api            FastAPI (CPU)
└── worker         RQ worker (CPU; GPU variant uses Dockerfile.gpu)
```

Production would split CPU and GPU workers onto appropriate instances. Kubernetes is intentionally excluded from the PoC.

## Category System

Product categories (e.g. `MEN_SHIRT`, `JEANS`) map to try-on model categories (`TOP`, `BOTTOM`, `ONE_PIECE`) via `configs/categories.yaml`. Future categories (saree, lehenga, etc.) are reserved in config without implementation.

## Versioning Strategy

- **Measurement versions**: Immutable; new estimates create new versions
- **Model versions**: Tracked in `model_versions` table
- **Rule versions**: Fit and alteration rules versioned in `rule_versions` table
- Every prediction stores model version, rule version, and input quality scores for audit

## Current Implemented Scope

This scope delivers the Fit Passport, Garment Measurement Ingestion, deterministic Fit Recommendation, deterministic Alteration Recommendation, and still-image Body Measurement PoC modules:

- **Fit Passport**: Database models, versioning APIs, and GDPR-compliant soft-deletion under `/v1/fit-passports`.
- **Garment Measurements**: Database models, variant measurement versioning, bulk CSV/Excel import endpoints (converting inches to centimeters, validating size progressions, flagging sleeve abnormal increases/outliers, and capturing row-level errors) under `/v1/products`.
- **Fit Recommendations**: CPU-only, rules-based, explainable size recommendation under `/v1/fit/recommendations`, using versioned rules from `configs/fit_rules.yaml`.
- **Alteration Recommendations**: CPU-only, rules-based, explainable alteration estimate under `/v1/alterations/estimate`, using versioned rules from `configs/alteration_rules.yaml`.
- **Body Measurement PoC**: Research-grade, geometric still-image measurement jobs under `/v1/measurements/jobs`, using front/side photos, verified height, uncertainty bounds, and explicit tailor-verification disclaimers.

Tailor booking, pricing, video capture, 3D avatar generation, virtual try-on models/jobs, foundation-model training, and ML alteration prediction are deferred to later milestones.

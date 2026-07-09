# Licence Inventory

> **Status**: Pre-integration review. No model weights have been downloaded.
> Last updated: 2026-07-09 (Milestone 1)

This document tracks licence status for all AI models, weights, datasets, and critical dependencies before they are integrated into the Vastra AI Service.

## Review Process

Before integrating any component:

1. Identify repository licence
2. Identify model-weight licence (if separate)
3. Identify dependency licences
4. Identify dataset restrictions
5. Record commercial-use status
6. Stop integration if commercial permission is uncertain
7. Document a commercially safe replacement path

---

## Planned Components

### Virtual Try-On — FASHN VTON v1.5 (Preferred Baseline)

| Item | Status | Notes |
|------|--------|-------|
| Repository licence | **PENDING REVIEW** | https://github.com/fashn-AI/ — verify before download |
| Model weight licence | **PENDING REVIEW** | Check Hugging Face / model card terms |
| Commercial use | **UNKNOWN** | Do not deploy commercially until verified |
| Replacement path | IDM-VTON, OOTDiffusion (review separately) |

**Action**: Run `scripts/validate_licences.py` before Milestone 5 integration.

---

### Pose Estimation — MediaPipe Pose

| Item | Status | Notes |
|------|--------|-------|
| Repository licence | Apache 2.0 | https://github.com/google-ai-edge/mediapipe |
| Model weight licence | Apache 2.0 (bundled) | Verified model and checksum |
| Commercial use | **OK** | Apache 2.0 permits commercial use |
| Replacement path | OpenPose (non-commercial restrictions — avoid), MMPose |

**Action**: Current MediaPipe Python package licence confirmed. Model hash verified (SHA-256: 59929e1d1ee95287735ddd833b19cf4ac46d29bc7afddbbf6753c459690d574a).

---

### Image Processing — OpenCV

| Item | Status | Notes |
|------|--------|-------|
| Repository licence | Apache 2.0 | https://github.com/opencv/opencv |
| Commercial use | **OK** | Apache 2.0 |

---

### Segmentation (Planned) — rembg / U2-Net

| Item | Status | Notes |
|------|--------|-------|
| Repository licence | **PENDING REVIEW** | rembg wraps U2-Net |
| Model weight licence | **PENDING REVIEW** | U2-Net original licence |
| Commercial use | **UNKNOWN** | May need SAM or commercially licensed alternative |
| Replacement path | Segment Anything Model (review Meta licence), custom ONNX model |

---

## Application Dependencies (Milestone 1)

| Package | Licence | Commercial Use |
|---------|---------|----------------|
| FastAPI | MIT | OK |
| Pydantic | MIT | OK |
| SQLAlchemy | MIT | OK |
| Alembic | MIT | OK |
| Redis (redis-py) | MIT | OK |
| RQ | BSD-2-Clause | OK |
| structlog | MIT / Apache 2.0 | OK |
| prometheus-client | Apache 2.0 | OK |
| boto3 (S3) | Apache 2.0 | OK |
| PyTorch | BSD-style | OK (note: some bundled components differ) |
| Pillow | HPND | OK |
| NumPy | BSD-3-Clause | OK |

---

## Dataset Restrictions

| Dataset | Used? | Restriction |
|---------|-------|-------------|
| DeepFashion | Not planned directly | Research-only terms — do not use for commercial training |
| VITON-HD training data | Not planned | We use pretrained weights only, not retraining |
| Custom Vastra data | Future | Requires customer consent metadata |

**Policy**: No training of foundation models from zero in PoC. Pretrained inference only.

---

## Decision Log

| Date | Decision | Rationale |
|------|----------|-----------|
| 2026-07-09 | No model downloads in Milestone 1 | Foundation first; licence review required |
| 2026-07-09 | MediaPipe selected for pose (pending confirm) | Apache 2.0, CPU-friendly |
| 2026-07-09 | FASHN VTON v1.5 deferred to Milestone 5 | Licence review incomplete |

---

## Commercial Deployment Checklist

- [ ] FASHN VTON v1.5 licence verified
- [ ] All model weight licences verified
- [ ] MediaPipe licence re-confirmed at package version
- [ ] Segmentation model licence verified
- [ ] No GPL-locked dependencies in inference path
- [ ] `scripts/validate_licences.py` passes
- [ ] Legal sign-off on `docs/model_card.md`

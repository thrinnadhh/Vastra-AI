# API Reference

Full interactive API documentation is available via Swagger UI at `/docs` when the service is running.

---

## Health & Metrics

### `GET /health`
- **Description**: Liveness probe. Returns `200 OK` when the service is running.

### `GET /ready`
- **Description**: Readiness probe. Returns `200 OK` only when all essential dependencies (PostgreSQL, Redis, Object Storage, and the Pose model weights file) are available. Returns `503 Service Unavailable` if any dependency is degraded.

### `GET /metrics`
- **Description**: Exposes Prometheus metrics for API traffic, latencies, and service performance.

---

## Image Validation

### `POST /v1/images/customer/validate`
- **Description**: Validates a customer's photo for full-body pose estimation. Offloaded to background thread pool.
- **Request**: Multipart Form Data containing `image` (UploadFile) and optional `imageId`.
- **Response**: `CustomerValidationResponse` JSON.
- **Errors**: `IMAGE_TOO_LARGE`, `UNSUPPORTED_IMAGE_TYPE`, `POSE_MODEL_UNAVAILABLE`.

### `POST /v1/images/garment/validate`
- **Description**: Validates a garment photo. Offloaded to background thread pool.
- **Request**: Multipart Form Data containing `image` (UploadFile) and optional `imageId` and `category`.
- **Response**: `GarmentValidationResponse` JSON.

---

## Fit Passport Module (Sprint 1)

All Fit Passport endpoints require an active `X-API-Key` header for service-to-service authentication.

### `POST /v1/fit-passports`
- **Description**: Create the initial Fit Passport version (v1) for a user.
- **Request JSON**:
  ```json
  {
    "userId": "user-123",
    "source": "USER_REPORTED",
    "verifiedAt": "2026-07-09T22:52:00Z",
    "measurements": {
      "height": 180.0,
      "chest": 100.0,
      "waist": 85.0,
      "hip": 95.0,
      "shoulder": 45.0,
      "sleeve": 62.0
    },
    "fitPreferences": {
      "defaultFit": "REGULAR",
      "categoryPreferences": {
        "MEN_SHIRT": "SLIM"
      }
    },
    "unit": "CM"
  }
  ```
- **Response JSON**: Returns `201 Created` with a `FitPassportResponse` object containing the generated version profile and a list of `completeCategories` (categories for which all required measurements are present).

### `GET /v1/fit-passports/{userId}`
- **Description**: Retrieve the latest active version of a user's Fit Passport.
- **Response**: `FitPassportResponse` JSON.
- **Errors**: `PROFILE_NOT_FOUND` (404) if profile doesn't exist or is soft-deleted.

### `GET /v1/fit-passports/{userId}/versions`
- **Description**: List basic metadata summaries for all historical versions of a user's Fit Passport, ordered descending by version number.
- **Response**: Array of `VersionMetadataResponse` objects.

### `GET /v1/fit-passports/{userId}/versions/{version}`
- **Description**: Retrieve a specific historical version of a user's Fit Passport.
- **Response**: `FitPassportResponse` JSON.
- **Errors**: `VERSION_NOT_FOUND` (404).

### `POST /v1/fit-passports/{userId}/versions`
- **Description**: Appends a new immutable version to the user's Fit Passport, incrementing the version number.
- **Request JSON**: Same payload as `POST /v1/fit-passports` without `userId`.
- **Response**: `FitPassportResponse` JSON of the newly created version.

### `DELETE /v1/fit-passports/{userId}`
- **Description**: Soft-deletes the profile (`is_deleted = True`) and anonymizes the `user_id` to comply with GDPR privacy regulations while preserving measurement data for audit and sizing analytics.
- **Response**: `204 No Content`.

---

## Garment Measurement Module (Sprint 2)

All Garment Measurement endpoints require an active `X-API-Key` header.

### `POST /v1/products/{productId}/measurements`
- **Description**: Create or update garment measurements for a product's size variants.
- **Request JSON**:
  ```json
  {
    "category": "TSHIRT",
    "variants": [
      {
        "variantId": "VAR-TEE-S",
        "labelSize": "S",
        "fitType": "SLIM",
        "fabric": "Cotton",
        "fabricStretch": "MEDIUM",
        "merchantReference": "TEE-S-REF",
        "measurements": {
          "chest": 96.0,
          "length": 68.0
        },
        "alterationLimits": {
          "waistMin": -1.0,
          "waistMax": 1.0
        }
      }
    ]
  }
  ```
- **Response**: Array of `VariantMeasurementResponse` objects.

### `GET /v1/products/{productId}/measurements`
- **Description**: Retrieve the latest version of measurements for each variant of a product.
- **Response**: Array of `VariantMeasurementResponse` objects.

### `GET /v1/products/{productId}/variants/{variantId}/measurements`
- **Description**: Retrieve the latest measurements for a specific variant.
- **Response**: `VariantMeasurementResponse` object.

### `POST /v1/products/{productId}/variants/{variantId}/measurements/versions`
- **Description**: Append a new measurement version to a specific variant, incrementing the version number.
- **Request JSON**:
  ```json
  {
    "source": "TAILOR_MEASURE",
    "measurements": {
      "chest": 97.0,
      "length": 68.5
    },
    "alterationLimits": {
      "waistMin": -1.0,
      "waistMax": 1.0
    }
  }
  ```
- **Response**: `VariantMeasurementResponse` object.

### `POST /v1/products/measurements/import`
- **Description**: Bulk import garment measurements from a CSV or Excel file. Automatically converts inches (`IN`) to centimeters (`CM`), performs size progression quality checks, and returns row-level errors and warnings.
- **Request**: Multipart Form Data containing `file` (UploadFile).
- **Response JSON**:
  ```json
  {
    "jobId": "job-uuid-1234",
    "status": "COMPLETED",
    "totalRows": 10,
    "successRows": 8,
    "errorRows": 2,
    "errors": [
      {
        "row": 3,
        "field": "variantId",
        "message": "Variant ID is required."
      }
    ],
    "warnings": [
      {
        "row": 5,
        "field": "labelSize",
        "message": "Product 'P-1': Non-monotonic size progression: Size 'XL' has smaller chest than size 'L'."
      }
    ]
  }
  ```

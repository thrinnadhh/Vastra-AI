# Privacy Policy — AI Service

## Data Handling

The Vastra AI Service processes customer photographs and body measurements solely for fit prediction and visual preview generation. It does not own the full customer profile system.

## Storage

- All images stored in private, encrypted object storage
- Access via time-limited signed URLs only
- No permanent public URLs returned
- No image bytes stored in PostgreSQL

## Logging

- Customer photos are never written to application logs
- Body measurements are never written to normal application logs
- Anonymous prediction IDs used for analytics

## Retention

Configurable per asset type in `configs/retention.yaml`:

| Asset Type | Default Retention |
|------------|-------------------|
| Customer images | 30 days |
| Garment images | 90 days |
| Generated previews | 7 days |
| Intermediate masks | 1 day |

## Consent

Consent metadata is stored alongside image references. Process-and-delete mode available for enhanced privacy.

## Access

- Service-to-service authentication only (API key)
- Access audit logs for all prediction requests
- Called by Vastra backend, not directly by mobile app

## Deletion

Image deletion endpoints will be implemented in Milestone 7.

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "vastra-ai-service"
    app_version: str = "0.1.0"
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    log_json: bool = True

    # API
    api_prefix: str = "/v1"
    api_key: str = "dev-api-key-change-in-production"
    cors_origins: list[str] = []

    # Database
    database_url: str = "postgresql+asyncpg://vastra:vastra@localhost:5432/vastra_ai"
    database_echo: bool = False
    database_pool_size: int = 5
    database_max_overflow: int = 10

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_health_check_timeout: float = 2.0

    # Object storage
    storage_backend: str = "local"  # local | s3
    storage_local_path: str = "./data/storage"
    storage_bucket: str = "vastra-ai"
    s3_endpoint_url: str | None = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_region: str = "us-east-1"
    signed_url_expiry_seconds: int = 3600

    # Metrics
    metrics_enabled: bool = True

    # Health
    health_check_timeout: float = 5.0

    # Upload Security
    max_upload_size: int = 10485760
    allowed_mime_types: list[str] = ["image/jpeg", "image/png", "image/webp"]
    max_decoded_width: int = 8000
    max_decoded_height: int = 8000
    max_total_pixels: int = 24000000


def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()

"""Unit tests for application configuration."""

from app.core.config import Settings


def test_default_settings() -> None:
    settings = Settings()
    assert settings.app_name == "vastra-ai-service"
    assert settings.api_prefix == "/v1"
    assert settings.storage_backend == "local"


def test_settings_override() -> None:
    settings = Settings(environment="test", api_key="custom-key")
    assert settings.environment == "test"
    assert settings.api_key == "custom-key"

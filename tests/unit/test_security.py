"""Unit tests for API key authentication."""

from app.core.config import Settings
from app.core.errors import AppError, app_error_handler
from app.core.security import verify_api_key
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient


def _build_app() -> FastAPI:
    app = FastAPI()
    app.state.settings = Settings(api_key="secret-key")
    app.add_exception_handler(AppError, app_error_handler)

    @app.get("/protected")
    async def protected(_: str = Depends(verify_api_key)) -> dict[str, bool]:
        return {"ok": True}

    return app


def test_verify_api_key_valid() -> None:
    client = TestClient(_build_app())
    response = client.get("/protected", headers={"X-API-Key": "secret-key"})
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_verify_api_key_missing() -> None:
    client = TestClient(_build_app())
    response = client.get("/protected")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_verify_api_key_invalid() -> None:
    client = TestClient(_build_app())
    response = client.get("/protected", headers={"X-API-Key": "wrong-key"})
    assert response.status_code == 401

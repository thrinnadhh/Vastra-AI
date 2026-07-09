"""Unit tests for local object storage."""

from pathlib import Path

import pytest
from app.storage.object_storage import LocalObjectStorage


@pytest.fixture
def storage(tmp_path: Path) -> LocalObjectStorage:
    return LocalObjectStorage(base_path=tmp_path / "objects")


@pytest.mark.asyncio
async def test_put_and_get_object(storage: LocalObjectStorage) -> None:
    key = "images/customer/test.jpg"
    data = b"fake-image-bytes"

    await storage.put_object(key, data, content_type="image/jpeg")
    assert await storage.exists(key)

    retrieved = await storage.get_object(key)
    assert retrieved == data


@pytest.mark.asyncio
async def test_delete_object(storage: LocalObjectStorage) -> None:
    key = "temp/mask.png"
    await storage.put_object(key, b"mask-data")
    assert await storage.exists(key)

    await storage.delete_object(key)
    assert not await storage.exists(key)


@pytest.mark.asyncio
async def test_generate_signed_url(storage: LocalObjectStorage) -> None:
    key = "previews/tryon-1.jpg"
    await storage.put_object(key, b"preview")

    url = await storage.generate_signed_url(key, expiry_seconds=600)
    assert "file://local-signed/" in url
    assert "expires=" in url


@pytest.mark.asyncio
async def test_get_nonexistent_object_raises(storage: LocalObjectStorage) -> None:
    with pytest.raises(FileNotFoundError):
        await storage.get_object("missing/key")

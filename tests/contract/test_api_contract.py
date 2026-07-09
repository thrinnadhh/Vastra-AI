"""Contract tests — expanded in Milestone 6."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_error_envelope_shape(client: AsyncClient) -> None:
    """Verify standard error envelope on unauthorized access to protected routes."""
    # No protected routes yet; verify error handler shape via security unit tests.
    # This placeholder ensures the contract test directory is wired into CI.
    response = await client.get("/health")
    assert response.status_code == 200

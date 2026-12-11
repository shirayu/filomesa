"""Model-management logging must not expose URL credentials."""

from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.infrastructure.providers.model_manager import ModelManager


@pytest.mark.asyncio
async def test_model_management_http_error_does_not_log_url_credentials(
    caplog: pytest.LogCaptureFixture,
) -> None:
    unsafe_url = "https://models.example/api?token=url-secret#fragment-secret"
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock(
        side_effect=httpx2.HTTPStatusError(
            "upstream failed",
            request=httpx2.Request("GET", unsafe_url),
            response=httpx2.Response(500),
        )
    )
    manager = ModelManager(unsafe_url, client)

    with caplog.at_level("WARNING", logger="filomesa.infrastructure.providers.model_manager"):
        result = await manager.get_model_state("mixtral")

    assert result is None
    assert "url-secret" not in caplog.text
    assert "fragment-secret" not in caplog.text

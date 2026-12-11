"""Regression tests for the E2E mock provider's server boundary."""

from __future__ import annotations

import pytest

from tests.e2e.openai_mock_provider import E2EOpenAIProvider


@pytest.mark.parametrize(
    "server_address",
    (
        ("127.0.0.1", "not-a-port"),
        ("127.0.0.1", -1),
        ("127.0.0.1", 65_536),
        ("127.0.0.1", True),
        ("", 1234),
        ("127.0.0.1",),
        ["127.0.0.1", 1234],
    ),
)
def test_base_url_rejects_malformed_server_address(server_address: object) -> None:
    provider = E2EOpenAIProvider()
    try:
        provider._server.server_address = server_address  # pyright: ignore[reportAttributeAccessIssue, reportAssignmentType]  # boundary mutation
        with pytest.raises(TypeError):
            _ = provider.base_url
    finally:
        provider._server.server_close()

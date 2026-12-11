"""E2E tests for the /health endpoint."""

import pytest
import requests


@pytest.mark.e2e
def test_health_returns_ok(base_url: str) -> None:
    """GET /health returns 200 with status ok when server is running."""
    response = requests.get(f"{base_url}/health", timeout=5)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "database" not in body


@pytest.mark.e2e
def test_health_is_unauthenticated(base_url: str) -> None:
    """GET /health must not require authentication."""
    response = requests.get(f"{base_url}/health", timeout=5)

    assert response.status_code != 401
    assert response.status_code != 403

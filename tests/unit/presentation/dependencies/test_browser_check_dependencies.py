"""Tests for isolated browser-check dependency behavior."""

from types import SimpleNamespace

from filomesa.presentation.dependencies import browser_check_dependencies as deps
from tests.unit.conftest import make_request as _make_request


def test_get_optional_litellm_context_catalog_client_disables_fake_startup_catalog() -> None:
    client = object()
    assert (
        deps.get_optional_litellm_context_catalog_client(
            _make_request(SimpleNamespace(litellm_context_catalog_client=client))
        )
        is client
    )
    assert (
        deps.get_optional_litellm_context_catalog_client(
            _make_request(SimpleNamespace(litellm_context_catalog_client=client, browser_check_fake_startup=object()))
        )
        is None
    )

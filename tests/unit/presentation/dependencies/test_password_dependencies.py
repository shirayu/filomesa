"""Tests for password dependency providers."""

from __future__ import annotations

from types import SimpleNamespace

from filomesa.presentation.dependencies import password_dependencies as deps
from tests.unit.conftest import make_request as _make_request


def test_state_accessors_return_state_objects() -> None:
    """Simple accessors should return state-bound singletons."""
    state = SimpleNamespace(
        password_service=object(),
        password_hasher=object(),
    )
    request = _make_request(state)

    assert deps.get_password_service(request) is state.password_service
    assert deps.get_password_hasher(request) is state.password_hasher

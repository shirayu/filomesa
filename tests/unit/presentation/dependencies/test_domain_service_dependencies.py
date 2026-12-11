"""Tests for presentation domain service dependencies."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.presentation.dependencies import domain_service_dependencies as deps
from tests.factories import make_typed_double
from tests.unit.conftest import make_request as _make_request


def test_get_state_singleton_caches() -> None:
    """_get_state_singleton should cache instances on app state."""
    state = SimpleNamespace()
    request = _make_request(state)
    factory_calls: list[int] = []

    class _CachedService:
        pass

    def _factory() -> _CachedService:
        factory_calls.append(1)
        return _CachedService()

    first: _CachedService = deps._get_state_singleton(request, "cached", _factory)
    second: _CachedService = deps._get_state_singleton(request, "cached", _factory)

    assert first is second
    assert factory_calls == [1]


@pytest.mark.asyncio
async def test_domain_service_singletons_cached_on_state() -> None:
    """Domain service getters should cache instances on app state."""
    state = SimpleNamespace(
        encryption_service=object(),
        password_service=object(),
        password_hasher=object(),
        api_key_domain_service=None,
        encryption_domain_service=None,
        password_domain_service=None,
    )
    request = _make_request(state)

    password_first = await deps.get_password_domain_service(request)
    password_second = await deps.get_password_domain_service(request)
    assert password_first is password_second

    encryption_first = await deps.get_encryption_domain_service(request)
    encryption_second = await deps.get_encryption_domain_service(request)
    assert encryption_first is encryption_second


@pytest.mark.asyncio
async def test_auth_session_token_domain_service_cached_on_state() -> None:
    """get_auth_session_token_domain_service should cache its instance on app state."""
    state = SimpleNamespace(auth_session_token_service=object(), auth_session_token_domain_service=None)
    request = _make_request(state)

    first = await deps.get_auth_session_token_domain_service(request)
    second = await deps.get_auth_session_token_domain_service(request)

    assert first is second


@pytest.mark.asyncio
async def test_api_key_domain_service_not_cached() -> None:
    """get_api_key_domain_service should create a fresh ApiKeyDomainService per call."""
    state = SimpleNamespace(
        encryption_service=object(),
    )
    request = _make_request(state)

    repo = make_typed_double(ApiKeyRepositoryInterface)
    user_repo = make_typed_double(UserRepositoryInterface)

    first = await deps.get_api_key_domain_service(
        request=request,
        api_key_repository=repo,
        user_repository=user_repo,
        encryption_service=state.encryption_service,
    )
    second = await deps.get_api_key_domain_service(
        request=request,
        api_key_repository=repo,
        user_repository=user_repo,
        encryption_service=state.encryption_service,
    )

    assert first is not second


@pytest.mark.asyncio
async def test_get_refresh_token_domain_service_cached_on_state() -> None:
    """get_refresh_token_domain_service should cache the instance on app state."""
    state = SimpleNamespace(refresh_token_service=object(), refresh_token_domain_service=None)
    request = _make_request(state)

    first = await deps.get_refresh_token_domain_service(request)
    second = await deps.get_refresh_token_domain_service(request)

    assert first is second

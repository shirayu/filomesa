"""Tests for auth use case dependency providers."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.local_credential_repository import LocalCredentialRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.presentation.dependencies import (
    auth_usecase_dependencies as auth_deps,
)
from tests.factories import make_typed_double


class _AuthConfigStub:
    def __init__(self, access_session_expire_seconds: int, refresh_token_expire_seconds: int = 2592000) -> None:
        self._access_session_expire_seconds = access_session_expire_seconds
        self._refresh_token_expire_seconds = refresh_token_expire_seconds

    @property
    def access_session_expire_seconds(self) -> int:
        return self._access_session_expire_seconds

    @property
    def refresh_token_expire_seconds(self) -> int:
        return self._refresh_token_expire_seconds


@pytest.mark.asyncio
async def test_auth_usecase_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """Auth dependency providers should wire use cases with services and config."""
    from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService

    current_uc = MagicMock(return_value=object())
    authenticate_uc = MagicMock(return_value=object())
    issuer_uc = MagicMock(return_value=object())
    refresh_uc = MagicMock(return_value=object())
    monkeypatch.setattr(auth_deps, "GetCurrentUserUseCase", current_uc)
    monkeypatch.setattr(auth_deps, "AuthenticateUserUseCase", authenticate_uc)
    monkeypatch.setattr(auth_deps, "IssueBrowserSessionUseCase", issuer_uc)
    monkeypatch.setattr(auth_deps, "RefreshTokenUseCase", refresh_uc)

    user_by_id = make_typed_double(UserByIdQueryRepositoryInterface)
    api_key_service = make_typed_double(ApiKeyDomainService)
    auth_session_token_service = make_typed_double(AuthSessionTokenDomainService)
    auth_config = _AuthConfigStub(900, 2592000)
    password_service = make_typed_double(PasswordDomainService)
    user_auth_repository = make_typed_double(LocalCredentialRepositoryInterface)
    refresh_token_domain_service = make_typed_double(RefreshTokenDomainService)
    uow = make_typed_double(UnitOfWorkInterface)

    result_current = await auth_deps.get_get_current_user_usecase(
        user_by_id_query=user_by_id,
        api_key_domain_service=api_key_service,
        auth_session_token_domain_service=auth_session_token_service,
        uow=uow,
    )
    issuer = await auth_deps.get_issue_browser_session_usecase(
        auth_session_token_domain_service=auth_session_token_service,
        refresh_token_domain_service=refresh_token_domain_service,
        uow=uow,
        auth_config=auth_config,
    )
    request = MagicMock()
    request.app.state.login_admission = object()
    request.app.state.dummy_password_hash = "dummy-hash"
    result_auth = await auth_deps.get_authenticate_user_usecase(
        request=request,
        local_credentials=user_auth_repository,
        password_domain_service=password_service,
        session_issuer=issuer,
    )
    result_refresh = await auth_deps.get_refresh_token_usecase(
        auth_session_token_domain_service=auth_session_token_service,
        refresh_token_domain_service=refresh_token_domain_service,
        uow=uow,
        auth_config=auth_config,
    )

    current_uc.assert_called_once_with(user_by_id, api_key_service, auth_session_token_service, uow)
    issuer_uc.assert_called_once_with(
        uow,
        auth_session_token_service,
        refresh_token_domain_service,
        auth_config.access_session_expire_seconds,
        auth_config.refresh_token_expire_seconds,
    )
    authenticate_uc.assert_called_once_with(
        user_auth_repository, password_service, issuer, request.app.state.login_admission, "dummy-hash"
    )
    refresh_uc.assert_called_once_with(
        auth_session_token_service,
        refresh_token_domain_service,
        uow,
        auth_config.access_session_expire_seconds,
        auth_config.refresh_token_expire_seconds,
    )
    assert result_current is current_uc.return_value
    assert result_auth is authenticate_uc.return_value
    assert result_refresh is refresh_uc.return_value


@pytest.mark.asyncio
async def test_get_logout_usecase(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_logout_usecase should wire LogoutUseCase with the unit of work."""
    logout_uc = MagicMock(return_value=object())
    monkeypatch.setattr(auth_deps, "LogoutUseCase", logout_uc)

    uow = make_typed_double(UnitOfWorkInterface)

    result = await auth_deps.get_logout_usecase(uow=uow)

    logout_uc.assert_called_once_with(uow)
    assert result is logout_uc.return_value


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider_name", "usecase_name"),
    [
        ("get_list_auth_sessions_usecase", "ListAuthSessionsUseCase"),
        ("get_revoke_auth_session_usecase", "RevokeAuthSessionUseCase"),
        ("get_logout_all_usecase", "LogoutAllUseCase"),
    ],
)
async def test_session_management_dependencies_wire_unit_of_work(
    monkeypatch: pytest.MonkeyPatch,
    provider_name: str,
    usecase_name: str,
) -> None:
    usecase = MagicMock(return_value=object())
    monkeypatch.setattr(auth_deps, usecase_name, usecase)
    uow = make_typed_double(UnitOfWorkInterface)

    result = await getattr(auth_deps, provider_name)(uow=uow)

    usecase.assert_called_once_with(uow)
    assert result is usecase.return_value

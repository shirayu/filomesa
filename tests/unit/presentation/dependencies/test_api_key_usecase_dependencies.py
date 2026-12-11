"""Tests for API key use case dependency providers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.presentation.dependencies import (
    api_key_usecase_dependencies as api_key_deps,
)
from tests.factories import make_typed_double
from tests.unit.conftest import make_request


@pytest.mark.asyncio
async def test_api_key_usecase_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """API key dependency providers should construct use cases with expected dependencies."""
    create_uc = MagicMock(return_value=object())
    list_uc = MagicMock(return_value=object())
    deactivate_uc = MagicMock(return_value=object())
    scopes_uc = MagicMock(return_value=object())
    monkeypatch.setattr(api_key_deps, "CreateApiKeyUseCase", create_uc)
    monkeypatch.setattr(api_key_deps, "ListApiKeysUseCase", list_uc)
    monkeypatch.setattr(api_key_deps, "DeactivateApiKeyUseCase", deactivate_uc)
    monkeypatch.setattr(api_key_deps, "GetApiKeyScopesUseCase", scopes_uc)

    request = make_request(SimpleNamespace())
    uow = make_typed_double(UnitOfWorkInterface)
    encryption_service = make_typed_double(EncryptionDomainService)
    domain_service = make_typed_double(ApiKeyDomainService)

    assert await api_key_deps.get_create_api_key_usecase(request, uow, encryption_service) is create_uc.return_value
    assert await api_key_deps.get_list_api_keys_usecase(domain_service) is list_uc.return_value
    assert await api_key_deps.get_deactivate_api_key_usecase(request, uow, encryption_service) is (
        deactivate_uc.return_value
    )
    assert await api_key_deps.get_get_api_key_scopes_usecase() is scopes_uc.return_value

    create_uc.assert_called_once_with(uow, encryption_service)
    list_uc.assert_called_once_with(domain_service)
    deactivate_uc.assert_called_once_with(uow, encryption_service)
    scopes_uc.assert_called_once_with()

"""Tests for the reserved browser-check user domain service."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.browser_check_user_domain_service import BrowserCheckUserDomainService
from filomesa.domain.value_objects.user_role import UserRole
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.user_repositories import StubLocalCredentialRepository, StubUserRepository

_EXPIRES_AT = datetime(2026, 1, 2, 12, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_create_user_rejects_a_username_outside_the_reserved_namespace() -> None:
    repository = StubUserRepository()
    service = BrowserCheckUserDomainService(
        repository, create_stub_password_domain_service(), StubLocalCredentialRepository(repository)
    )

    with pytest.raises(AppException) as exc_info:
        await service.create_user(
            username="ordinary-user",
            password="ValidPass123!",
            role=UserRole.USER,
            expires_at=_EXPIRES_AT,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    repository.get_user_by_username_calls.assert_not_called()


@pytest.mark.asyncio
async def test_create_user_maps_weak_password_validation_to_field_invalid() -> None:
    repository = StubUserRepository()
    service = BrowserCheckUserDomainService(
        repository, create_stub_password_domain_service(), StubLocalCredentialRepository(repository)
    )

    with pytest.raises(AppException) as exc_info:
        await service.create_user(
            username="browser-check-weak",
            password="weak",
            role=UserRole.USER,
            expires_at=_EXPIRES_AT,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    repository.get_user_by_username_calls.assert_not_called()


@pytest.mark.asyncio
async def test_create_user_rejects_an_existing_reserved_username() -> None:
    repository = StubUserRepository()
    repository.add_user(User(id=uuid4(), username="browser-check-existing"))
    service = BrowserCheckUserDomainService(
        repository, create_stub_password_domain_service(), StubLocalCredentialRepository(repository)
    )

    with pytest.raises(AppException) as exc_info:
        await service.create_user(
            username="browser-check-existing",
            password="ValidPass123!",
            role=UserRole.USER,
            expires_at=_EXPIRES_AT,
        )

    assert exc_info.value.error_code == ValidationErrorCode.USER_ALREADY_EXISTS
    assert repository.create_user_calls.call_count == 0


@pytest.mark.asyncio
async def test_create_user_rejects_repository_result_without_id(monkeypatch: pytest.MonkeyPatch) -> None:
    repository = StubUserRepository()
    monkeypatch.setattr(
        repository,
        "create_user",
        AsyncMock(spec=UserRepositoryInterface, return_value=User(username="browser-check-no-id")),
    )
    service = BrowserCheckUserDomainService(
        repository, create_stub_password_domain_service(), StubLocalCredentialRepository(repository)
    )

    with pytest.raises(AppException) as exc_info:
        await service.create_user(
            username="browser-check-no-id",
            password="ValidPass123!",
            role=UserRole.USER,
            expires_at=_EXPIRES_AT,
        )

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING

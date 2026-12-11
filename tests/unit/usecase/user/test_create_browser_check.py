"""Tests for execution-scoped browser-check user creation."""

from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.user.create import CreateUserUseCase, CreateUserUseCaseRequest
from filomesa.usecase.user.create_browser_check import (
    CreateBrowserCheckUserUseCase,
    CreateBrowserCheckUserUseCaseRequest,
)
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_browser_check_user_uses_database_clock_for_24_hour_expiration() -> None:
    uow = StubUnitOfWork()
    database_now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    uow._database_clock.now = database_now
    use_case = CreateBrowserCheckUserUseCase(
        uow=uow,
        password_service=create_stub_password_domain_service(),
    )

    result = await use_case.execute(
        CreateBrowserCheckUserUseCaseRequest(
            username="browser-check-run",
            password="ValidPass123!",
            role=UserRole.USER,
        )
    )

    assert result.user.expires_at == database_now + timedelta(hours=24)
    uow.assert_committed()


@pytest.mark.asyncio
async def test_normal_create_user_cannot_claim_reserved_prefix() -> None:
    uow = StubUnitOfWork()
    use_case = CreateUserUseCase(uow, create_stub_password_domain_service())

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            CreateUserUseCaseRequest(
                username="browser-check-run",
                email=None,
                password="ValidPass123!",
                role=UserRole.USER,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

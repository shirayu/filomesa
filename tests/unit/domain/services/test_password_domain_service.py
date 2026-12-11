"""Tests for Password Domain Service."""

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.password_service import PasswordDomainService
from tests.unit.stubs.domain_services import StubPasswordHasher, StubPasswordService


class TestPasswordDomainService:
    """Test cases for PasswordDomainService."""

    @pytest.fixture
    def password_domain_service(self) -> PasswordDomainService:
        """PasswordDomainService instance with stubbed dependencies."""
        return PasswordDomainService(StubPasswordService(), StubPasswordHasher())

    @pytest.mark.asyncio
    async def test_create_secure_password_hash_weak_password(
        self,
        password_domain_service: PasswordDomainService,
    ) -> None:
        """Weak passwords should raise AppException with PASSWORD_WEAK."""
        with pytest.raises(AppException) as exc_info:
            await password_domain_service.create_secure_password_hash("weak")

        assert exc_info.value.error_code is ValidationErrorCode.PASSWORD_WEAK

    @pytest.mark.asyncio
    async def test_create_secure_password_hash_success(
        self,
        password_domain_service: PasswordDomainService,
    ) -> None:
        """Strong passwords should be hashed via the password hasher."""
        result = await password_domain_service.create_secure_password_hash("StrongPass123!")

        assert result == "hashed_StrongPass123!"

    @pytest.mark.asyncio
    async def test_authenticate_password_delegates_to_verify(
        self,
        password_domain_service: PasswordDomainService,
    ) -> None:
        """authenticate_password should delegate to verify_password."""
        hashed_password = "hashed_plain"

        result = await password_domain_service.authenticate_password("plain", hashed_password)

        assert result is True

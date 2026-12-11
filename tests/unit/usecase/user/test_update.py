"""Tests for UpdateUserUseCase."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.user.update import (
    UpdateUserUseCase,
    UpdateUserUseCaseRequest,
    UpdateUserUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.stubs.user_repositories import StubUserRepository


def _build_self_demotion_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, role=UserRole.USER)


def _build_self_deactivation_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, is_active=False)


def _build_self_username_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, username="renamed-admin")


def _build_self_email_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, email="renamed-admin@example.com")


def _build_self_password_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, password="NewPassword123!")


def _build_self_admin_role_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, role=UserRole.ADMIN)


def _build_self_active_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, is_active=True)


class TestUpdateUserUseCase:
    """Test cases for UpdateUserUseCase."""

    @pytest.fixture
    def stub_unit_of_work(self) -> StubUnitOfWork:
        """Stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def stub_user_repository(self, stub_unit_of_work: StubUnitOfWork) -> StubUserRepository:
        """Stub user repository."""
        return stub_unit_of_work.user

    @pytest.fixture
    def password_service(self) -> PasswordDomainService:
        """Stub password domain service."""
        return create_stub_password_domain_service()

    @pytest.fixture
    def use_case(self, stub_unit_of_work: StubUnitOfWork, password_service: PasswordDomainService) -> UpdateUserUseCase:
        """Create UpdateUserUseCase instance."""
        return UpdateUserUseCase(stub_unit_of_work, password_service)

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def actor_user_id(self) -> uuid.UUID:
        """Sample distinct actor ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000002")

    @pytest.fixture
    def sample_user(
        self,
        user_id: uuid.UUID,
        stub_user_repository: StubUserRepository,
        sample_user_factory: Callable[..., User],
    ) -> User:
        """Sample user."""
        user = sample_user_factory(user_id=user_id)
        stub_user_repository._users[user_id] = user
        stub_user_repository._passwords["testuser"] = "hashed_password123"
        return user

    @pytest.mark.asyncio
    async def test_update_user_success_all_fields(
        self,
        use_case: UpdateUserUseCase,
        stub_unit_of_work: StubUnitOfWork,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful user update with all fields."""
        # Setup
        request = UpdateUserUseCaseRequest(
            user_id=user_id,
            actor_user_id=actor_user_id,
            username="updateduser",
            email="updated@example.com",
            password="NewPassword123!",
            role=UserRole.ADMIN,
            is_active=False,
        )

        # Execute
        result: UpdateUserUseCaseResponse = await use_case.execute(request)

        # Verify
        assert isinstance(result, UpdateUserUseCaseResponse)
        user: User = result.user
        assert user.username == "updateduser"
        assert user.email == "updated@example.com"
        assert user.role == UserRole.ADMIN
        assert user.is_active is False

        # Verify repository was called
        assert stub_user_repository.update_user_calls.call_count == 1
        stub_unit_of_work.api_key_user_revoker.deactivate_all_for_user_calls.assert_called_once_with(user_id)
        stub_unit_of_work.assert_committed()

    @pytest.mark.asyncio
    async def test_update_user_success_username_only(
        self,
        use_case: UpdateUserUseCase,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful user update with only username."""
        # Setup
        request = UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=actor_user_id, username="newusername")

        # Execute
        result: UpdateUserUseCaseResponse = await use_case.execute(request)

        # Verify
        user: User = result.user
        assert user.username == "newusername"
        assert stub_user_repository.update_user_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_update_user_success_email_only(
        self,
        use_case: UpdateUserUseCase,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful user update with only email."""
        # Setup
        request = UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=actor_user_id, email="newemail@example.com")

        # Execute
        result: UpdateUserUseCaseResponse = await use_case.execute(request)

        # Verify
        user: User = result.user
        assert user.email == "newemail@example.com"

    @pytest.mark.asyncio
    async def test_update_user_success_password_only(
        self,
        use_case: UpdateUserUseCase,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful user update with only password."""
        # Setup
        request = UpdateUserUseCaseRequest(
            user_id=user_id,
            actor_user_id=actor_user_id,
            password="NewPassword123!",
        )

        # Execute
        result: UpdateUserUseCaseResponse = await use_case.execute(request)

        # Verify
        user: User = result.user
        assert user.id == user_id
        assert stub_user_repository._passwords["testuser"] == "hashed_NewPassword123!"

    @pytest.mark.asyncio
    async def test_update_user_password_revokes_auth_and_refresh_sessions(
        self,
        use_case: UpdateUserUseCase,
        stub_unit_of_work: StubUnitOfWork,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Password reset should revoke every active session family before commit."""
        now = datetime.now(UTC)
        await stub_unit_of_work.auth_session.add(
            AuthSession(
                id=uuid.uuid4(),
                user_id=user_id,
                token_hash=AuthSessionTokenHash.validate("a" * 64),
                expires_at=now + timedelta(hours=1),
            )
        )
        await stub_unit_of_work.refresh_session.add(
            RefreshSession(
                id=uuid.uuid4(),
                user_id=user_id,
                token_hash=RefreshTokenHash.validate("b" * 64),
                token_family_id=uuid.uuid4(),
                expires_at=now + timedelta(days=1),
            )
        )
        api_key = ApiKey(
            id=uuid.uuid4(),
            name="old-key",
            scope=UserRole.USER,
            is_active=True,
            last_used_at=None,
            expires_at=None,
            created_at=now,
            created_by=user_id,
        )
        stub_unit_of_work.api_key.add_api_key(api_key)

        await use_case.execute(
            UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=actor_user_id, password="NewPassword123!")
        )

        assert all(session.revoked_at is not None for session in stub_unit_of_work.auth_session.sessions.values())
        assert all(session.revoked_at is not None for session in stub_unit_of_work.refresh_session.sessions.values())
        assert api_key.is_active is False
        stub_unit_of_work.api_key_user_revoker.deactivate_all_for_user_calls.assert_called_once_with(user_id)

    @pytest.mark.asyncio
    async def test_update_user_success_role_only(
        self,
        use_case: UpdateUserUseCase,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful user update with only role."""
        # Setup
        request = UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=actor_user_id, role=UserRole.ADMIN)

        # Execute
        result: UpdateUserUseCaseResponse = await use_case.execute(request)

        # Verify
        user: User = result.user
        assert user.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_update_user_success_is_active_only(
        self,
        use_case: UpdateUserUseCase,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test successful user update with only is_active."""
        # Setup
        request = UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=actor_user_id, is_active=False)

        # Execute
        result: UpdateUserUseCaseResponse = await use_case.execute(request)

        # Verify
        user: User = result.user
        assert user.is_active is False

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "request_factory",
        [
            pytest.param(_build_self_demotion_request, id="self-demotion"),
            pytest.param(_build_self_deactivation_request, id="self-deactivation"),
        ],
    )
    async def test_update_user_rejects_self_demotion_and_deactivation(
        self,
        use_case: UpdateUserUseCase,
        stub_unit_of_work: StubUnitOfWork,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        sample_user: User,
        request_factory: Callable[[uuid.UUID], UpdateUserUseCaseRequest],
    ) -> None:
        """An admin cannot demote or deactivate their own account."""
        sample_user.role = UserRole.ADMIN

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request_factory(user_id))

        assert exc_info.value.error_code is AuthErrorCode.ADMIN_SELF_OPERATION_FORBIDDEN
        assert stub_user_repository.update_user_calls.call_count == 0
        stub_unit_of_work.assert_not_committed()
        stub_unit_of_work.assert_rolled_back()
        assert sample_user.role is UserRole.ADMIN
        assert sample_user.is_active is True

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "request_factory",
        [
            pytest.param(_build_self_username_request, id="username"),
            pytest.param(_build_self_email_request, id="email"),
            pytest.param(_build_self_password_request, id="password"),
            pytest.param(_build_self_admin_role_request, id="admin-role-no-op"),
            pytest.param(_build_self_active_request, id="active-no-op"),
        ],
    )
    async def test_update_user_allows_safe_self_update(
        self,
        use_case: UpdateUserUseCase,
        stub_unit_of_work: StubUnitOfWork,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        sample_user: User,
        request_factory: Callable[[uuid.UUID], UpdateUserUseCaseRequest],
    ) -> None:
        """An admin may update credentials and harmless no-op admin fields."""
        sample_user.role = UserRole.ADMIN

        result = await use_case.execute(request_factory(user_id))

        assert result.user.id == user_id
        assert stub_user_repository.update_user_calls.call_count == 1
        stub_unit_of_work.assert_committed()

    @pytest.mark.asyncio
    async def test_update_user_requires_actor_id(
        self,
        use_case: UpdateUserUseCase,
        stub_unit_of_work: StubUnitOfWork,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """A missing principal identity fails closed before repository mutation."""
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(UpdateUserUseCaseRequest(user_id=user_id, username="candidate"))

        assert exc_info.value.error_code is AuthErrorCode.USER_ID_MISSING
        assert stub_user_repository.update_user_calls.call_count == 0
        stub_unit_of_work.assert_not_committed()
        stub_unit_of_work.assert_rolled_back()

    @pytest.mark.asyncio
    async def test_update_user_all_none_values(
        self,
        use_case: UpdateUserUseCase,
        stub_user_repository: StubUserRepository,
        user_id: uuid.UUID,
        actor_user_id: uuid.UUID,
        sample_user: User,
    ) -> None:
        """Test user update with all None values (no changes)."""
        # Setup
        request = UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=actor_user_id)

        # Execute
        result: UpdateUserUseCaseResponse = await use_case.execute(request)

        # Verify
        user: User = result.user
        assert user.id == user_id
        assert stub_user_repository.update_user_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_update_user_domain_failure_rolls_back_without_commit(
        self,
        use_case: UpdateUserUseCase,
        stub_unit_of_work: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        """A domain failure must not commit an update transaction."""
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(
                UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4(), username="candidate")
            )

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        stub_unit_of_work.assert_not_committed()
        stub_unit_of_work.assert_rolled_back()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error_message, expected_code",
        [
            ("User not found", ServerErrorCode.NOT_FOUND),
            ("Username already exists", ValidationErrorCode.USER_ALREADY_EXISTS),
            ("Email already exists", ValidationErrorCode.EMAIL_ALREADY_EXISTS),
            ("Unsupported change", ValidationErrorCode.FIELD_INVALID),
        ],
    )
    async def test_update_user_value_error_translations(
        self,
        error_message: str,
        expected_code: ServerErrorCode | ValidationErrorCode,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """ValueErrors from domain service must translate to AppExceptions."""

        mock_update_user = AsyncMock(spec=UserDomainService.update_user, side_effect=ValueError(error_message))
        monkeypatch.setattr(UserDomainService, "update_user", mock_update_user)
        stub_unit_of_work = StubUnitOfWork()
        use_case = UpdateUserUseCase(stub_unit_of_work, create_stub_password_domain_service())

        request = UpdateUserUseCaseRequest(user_id=uuid.uuid4(), actor_user_id=uuid.uuid4(), username="candidate")

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == expected_code
        mock_update_user.assert_awaited_once()
        stub_unit_of_work.assert_not_committed()
        stub_unit_of_work.assert_rolled_back()

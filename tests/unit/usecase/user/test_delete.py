"""Tests for DeleteUserUseCase."""

import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.password_service import (
    PasswordDomainService,
    PasswordHasherInterface,
    PasswordServiceInterface,
)
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.user.delete import (
    DeleteUserUseCase,
    DeleteUserUseCaseRequest,
    DeleteUserUseCaseResponse,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class StubPasswordServiceImpl(PasswordServiceInterface):
    """Stub password service implementation for testing."""

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password."""
        return f"hashed_{password}"

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password."""
        return hashed_password == f"hashed_{plain_password}"

    @staticmethod
    def is_strong_password(password: str) -> bool:
        """Check if password is strong enough."""
        return True  # Always return True for testing


class StubPasswordHasherImpl(PasswordHasherInterface):
    """Stub async password hasher implementation for testing."""

    async def hash_password(self, password: str) -> str:
        """Hash a password."""
        return f"hashed_{password}"

    async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password."""
        return hashed_password == f"hashed_{plain_password}"


class TestDeleteUserUseCase:
    """Test cases for DeleteUserUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def password_service(self) -> PasswordDomainService:
        """Create stub password service."""
        return PasswordDomainService(StubPasswordServiceImpl(), StubPasswordHasherImpl())

    @pytest.fixture
    def storage(self) -> AsyncMock:
        """Create media storage mock."""
        return AsyncMock(spec=MediaStorageInterface)

    @pytest.fixture
    def use_case(
        self,
        uow: StubUnitOfWork,
        password_service: PasswordDomainService,
        storage: AsyncMock,
    ) -> DeleteUserUseCase:
        """Create DeleteUserUseCase instance."""
        return DeleteUserUseCase(uow=uow, password_service=password_service, storage=storage)

    @pytest.fixture
    def user_id(self):
        """Sample user ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def admin_id(self):
        """Sample admin ID."""
        return uuid.UUID("00000000-0000-0000-0000-000000000002")

    @pytest.mark.asyncio
    async def test_delete_user_success(
        self, use_case: DeleteUserUseCase, uow: StubUnitOfWork, user_id: uuid.UUID, admin_id: uuid.UUID
    ) -> None:
        """Test successful user deletion."""
        # Setup - create user
        user = User(
            id=user_id,
            username="testuser",
            email="test@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=None,
        )
        uow.user._users[user_id] = user

        # Execute
        request = DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=admin_id)
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, DeleteUserUseCaseResponse)
        assert result.success is True
        assert uow._committed is True
        assert user_id not in uow.user._users

    @pytest.mark.asyncio
    async def test_delete_user_can_leave_storage_cleanup_to_caller(
        self,
        use_case: DeleteUserUseCase,
        uow: StubUnitOfWork,
        storage: AsyncMock,
        user_id: uuid.UUID,
        admin_id: uuid.UUID,
    ) -> None:
        uow.user._users[user_id] = User(
            id=user_id,
            username="testuser",
            email="test@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=None,
        )

        result = await use_case.execute(
            DeleteUserUseCaseRequest(
                user_id=user_id,
                actor_user_id=admin_id,
                cleanup_storage=False,
            )
        )

        assert result.success is True
        assert uow._committed is True
        storage.delete_prefix.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_delete_user_requires_an_active_admin_when_requested(
        self,
        use_case: DeleteUserUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        admin_id: uuid.UUID,
    ) -> None:
        uow.user._users[admin_id] = User(
            id=admin_id,
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=None,
        )
        uow.user._users[user_id] = User(
            id=user_id,
            username="target",
            email="target@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=None,
        )

        result = await use_case.execute(
            DeleteUserUseCaseRequest(
                user_id=user_id,
                actor_user_id=admin_id,
                require_active_admin=True,
                cleanup_storage=False,
            )
        )

        assert result.success is True
        assert uow.user.get_active_admins_for_update_calls.call_count == 2

    @pytest.mark.asyncio
    async def test_delete_user_rejects_missing_storage_configuration(
        self,
        uow: StubUnitOfWork,
        password_service: PasswordDomainService,
        user_id: uuid.UUID,
        admin_id: uuid.UUID,
    ) -> None:
        uow.user._users[user_id] = User(
            id=user_id,
            username="target",
            email="target@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=None,
        )
        use_case = DeleteUserUseCase(uow=uow, password_service=password_service, storage=None)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=admin_id))

        assert exc_info.value.error_code is ServerErrorCode.CONFIGURATION_ERROR
        assert uow._committed is True

    @pytest.mark.asyncio
    async def test_delete_user_rejects_self_operation(
        self,
        use_case: DeleteUserUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        """An admin cannot delete their own account."""
        uow.user._users[user_id] = User(
            id=user_id,
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=None,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=user_id))

        assert exc_info.value.error_code is AuthErrorCode.ADMIN_SELF_OPERATION_FORBIDDEN
        assert user_id in uow.user._users
        uow.assert_not_committed()
        uow.assert_rolled_back()

    @pytest.mark.asyncio
    async def test_delete_user_requires_actor_id(
        self,
        use_case: DeleteUserUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
    ) -> None:
        """A missing principal identity fails closed before deletion."""
        uow.user._users[user_id] = User(
            id=user_id,
            username="target",
            email="target@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=None,
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(DeleteUserUseCaseRequest(user_id=user_id))

        assert exc_info.value.error_code is AuthErrorCode.USER_ID_MISSING
        assert user_id in uow.user._users
        uow.assert_not_committed()
        uow.assert_rolled_back()

    @pytest.mark.asyncio
    async def test_delete_user_not_found(
        self, use_case: DeleteUserUseCase, uow: StubUnitOfWork, user_id: uuid.UUID, admin_id: uuid.UUID
    ) -> None:
        """Test user deletion when user not found."""
        # Execute and verify (no user setup - user doesn't exist)
        request = DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=admin_id)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND
        assert "User not found" in str(exc_info.value)
        assert uow._committed is False

    @pytest.mark.asyncio
    async def test_delete_user_value_error_propagation(
        self,
        use_case: DeleteUserUseCase,
        user_id: uuid.UUID,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """ValueError from domain service should map to FIELD_INVALID."""

        async def raise_value_error(self: UserDomainService, user_id: uuid.UUID) -> bool:
            raise ValueError("identifier format invalid")

        monkeypatch.setattr(UserDomainService, "delete_user", raise_value_error)

        request = DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4())
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    @pytest.mark.asyncio
    async def test_delete_user_unexpected_error_propagates_and_rolls_back(
        self,
        use_case: DeleteUserUseCase,
        uow: StubUnitOfWork,
        storage: AsyncMock,
        user_id: uuid.UUID,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Unexpected domain-service failures must roll back without media cleanup."""
        error = RuntimeError("user repository unavailable")

        async def raise_runtime_error(self: UserDomainService, user_id: uuid.UUID) -> bool:
            raise error

        monkeypatch.setattr(UserDomainService, "delete_user", raise_runtime_error)

        with pytest.raises(RuntimeError, match="user repository unavailable") as exc_info:
            await use_case.execute(DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4()))

        assert exc_info.value is error
        uow.assert_not_committed()
        uow.assert_rolled_back()
        storage.delete_prefix.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_delete_user_response_false_raises_exception(
        self, use_case: DeleteUserUseCase, uow: StubUnitOfWork, user_id: uuid.UUID, admin_id: uuid.UUID
    ) -> None:
        """Test that deletion failure (False return) raises NOT_FOUND exception."""
        # Execute and verify (no user setup - delete will return False)
        request = DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=admin_id)

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND
        assert "User not found" in str(exc_info.value)
        assert uow._committed is False

"""Tests for usecase common interfaces."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.common.interfaces import UseCaseContextInterface, UseCaseExecutionContext
from filomesa.usecase.common.types import UseCaseRequest


class TestCurrentUserProviderProtocol:
    """Test cases for CurrentUserProviderProtocol."""

    class MockCurrentUserProvider:
        """Mock implementation of CurrentUserProviderProtocol."""

        def __init__(self, user: User):
            self._user: User = user

        def get_current_user(self) -> User:
            """Get the current authenticated user."""
            return self._user

        def get_current_user_id(self) -> uuid.UUID:
            """Get the current authenticated user ID."""
            if self._user.id is None:
                raise AppException(AuthErrorCode.USER_ID_MISSING)
            return self._user.id

    def test_protocol_implementation_get_current_user(self, sample_user: User) -> None:
        """Test that protocol implementation provides current user."""
        # Setup
        provider = self.MockCurrentUserProvider(sample_user)

        # Execute
        user = provider.get_current_user()

        # Verify
        assert user.id == sample_user.id
        assert user.username == "testuser"
        assert user.email == "test@example.com"

    def test_protocol_implementation_get_current_user_id(self, sample_user: User) -> None:
        """Test that protocol implementation provides current user ID."""
        # Setup
        provider = self.MockCurrentUserProvider(sample_user)

        # Execute
        user_id = provider.get_current_user_id()

        # Verify
        assert user_id == sample_user.id

    def test_protocol_implementation_user_id_missing(self) -> None:
        """Test that protocol implementation handles missing user ID."""
        # Setup
        user_without_id = User(
            id=None,
            username="noiduser",
            email="noid@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        provider = self.MockCurrentUserProvider(user_without_id)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            provider.get_current_user_id()

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING


class TestUseCaseContextInterface:
    """Test cases for UseCaseContextInterface."""

    class MockUseCaseContext(UseCaseContextInterface):
        """Mock implementation of UseCaseContextInterface."""

        def __init__(self, user: User):
            self._user: User = user

        def get_current_user(self) -> User:
            """Get the current authenticated user."""
            return self._user

        def get_current_user_id(self) -> uuid.UUID:
            """Get the current authenticated user ID."""
            if self._user.id is None:
                raise AppException(AuthErrorCode.USER_ID_MISSING)
            return self._user.id

    def test_interface_implementation_get_current_user(self, sample_user: User) -> None:
        """Test that interface implementation provides current user."""
        # Setup
        context = self.MockUseCaseContext(sample_user)

        # Execute
        user = context.get_current_user()

        # Verify
        assert isinstance(user, User)
        assert user.id == sample_user.id
        assert user.username == "testuser"

    def test_interface_implementation_get_current_user_id(self, sample_user: User) -> None:
        """Test that interface implementation provides current user ID."""
        # Setup
        context = self.MockUseCaseContext(sample_user)

        # Execute
        user_id = context.get_current_user_id()

        # Verify
        assert isinstance(user_id, uuid.UUID)
        assert user_id == sample_user.id

    def test_interface_implementation_user_id_missing(self) -> None:
        """Test that interface implementation handles missing user ID."""
        # Setup
        user_without_id = User(
            id=None,
            username="noiduser",
            email="noid@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        context = self.MockUseCaseContext(user_without_id)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            context.get_current_user_id()

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING


class TestUseCaseExecutionContext:
    """Test cases for UseCaseExecutionContext."""

    @pytest.fixture
    def admin_user(self) -> User:
        """Sample admin user."""
        return User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="adminuser",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
            created_at=datetime.now(UTC),
        )

    def test_execution_context_initialization(self, sample_user: User) -> None:
        """Test execution context initialization with user."""
        # Execute
        context = UseCaseExecutionContext(current_user=sample_user)

        # Verify
        assert context._current_user == sample_user

    def test_execution_context_get_current_user(self, sample_user: User) -> None:
        """Test getting current user from execution context."""
        # Setup
        context = UseCaseExecutionContext(current_user=sample_user)

        # Execute
        user = context.get_current_user()

        # Verify
        assert user == sample_user
        assert user.id == sample_user.id
        assert user.username == "testuser"
        assert user.email == "test@example.com"

    def test_execution_context_get_current_user_id(self, sample_user: User) -> None:
        """Test getting current user ID from execution context."""
        # Setup
        context = UseCaseExecutionContext(current_user=sample_user)

        # Execute
        user_id = context.get_current_user_id()

        # Verify
        assert user_id == sample_user.id
        assert isinstance(user_id, uuid.UUID)

    def test_execution_context_with_admin_user(self, admin_user: User) -> None:
        """Test execution context with admin user."""
        # Setup
        context = UseCaseExecutionContext(current_user=admin_user)

        # Execute
        user = context.get_current_user()
        user_id = context.get_current_user_id()

        # Verify
        assert user.role == UserRole.ADMIN
        assert user.username == "adminuser"
        assert user_id == admin_user.id

    def test_execution_context_user_id_missing_raises_exception(self) -> None:
        """Test that missing user ID raises AppException."""
        # Setup
        user_without_id = User(
            id=None,
            username="noiduser",
            email="noid@example.com",
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        context = UseCaseExecutionContext(current_user=user_without_id)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            context.get_current_user_id()

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING

    def test_execution_context_inactive_user(self) -> None:
        """Test execution context with inactive user."""
        # Setup
        inactive_user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
            username="inactiveuser",
            email="inactive@example.com",
            role=UserRole.USER,
            is_active=False,
            created_at=datetime.now(UTC),
        )
        context = UseCaseExecutionContext(current_user=inactive_user)

        # Execute
        user = context.get_current_user()

        # Verify
        assert user.is_active is False
        assert user.username == "inactiveuser"

    def test_execution_context_user_without_email(self) -> None:
        """Test execution context with user without email."""
        # Setup
        user_no_email = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000004"),
            username="noemailuser",
            email=None,
            role=UserRole.USER,
            is_active=True,
            created_at=datetime.now(UTC),
        )
        context = UseCaseExecutionContext(current_user=user_no_email)

        # Execute
        user = context.get_current_user()

        # Verify
        assert user.email is None
        assert user.username == "noemailuser"

    def test_execution_context_preserves_user_reference(self, sample_user: User) -> None:
        """Test that execution context preserves user reference."""
        # Setup
        context = UseCaseExecutionContext(current_user=sample_user)

        # Execute - get user multiple times
        user1 = context.get_current_user()
        user2 = context.get_current_user()

        # Verify - should be same object
        assert user1 is user2
        assert user1 is sample_user

    def test_execution_context_type_safety(self, sample_user: User) -> None:
        """Test execution context maintains type safety."""
        # Setup
        context = UseCaseExecutionContext(current_user=sample_user)

        # Execute
        user = context.get_current_user()
        user_id = context.get_current_user_id()

        # Verify types
        assert isinstance(user, User)
        assert isinstance(user_id, uuid.UUID)
        assert isinstance(user.username, str)
        assert user.role in [UserRole.USER, UserRole.ADMIN]
        assert isinstance(user.is_active, bool)
        assert isinstance(user.created_at, datetime)


class TestUseCaseRequestBase:
    """Tests for UseCaseRequest helper methods."""

    class SampleRequest(UseCaseRequest):
        """Sample request for testing get_set_fields."""

        field_one: int | None = None
        field_two: str | None = None

    def test_get_set_fields_returns_only_explicit_values(self) -> None:
        """get_set_fields should include only the fields explicitly provided."""
        request = self.SampleRequest(field_one=1)

        set_fields = request.get_set_fields()

        assert set_fields == {"field_one": 1}
        assert "field_two" not in set_fields

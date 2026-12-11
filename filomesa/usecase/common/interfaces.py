from typing import Protocol

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import UserId


class CurrentUserProviderProtocol(Protocol):
    """Protocol for providing current user context to use cases."""

    def get_current_user(self) -> User:
        """Get the current authenticated user."""
        ...  # pragma: no cover

    def get_current_user_id(self) -> UserId:
        """Get the current authenticated user ID."""
        ...  # pragma: no cover


class UseCaseContextInterface(Protocol):
    """Base interface for use case execution context.

    Provides common dependencies and context information
    that use cases need to execute business logic.
    """

    def get_current_user(self) -> User:
        """Get the current authenticated user.

        Returns:
            The authenticated user making the request

        Raises:
            AppException: If no user is authenticated
        """
        ...  # pragma: no cover

    def get_current_user_id(self) -> UserId:
        """Get the current authenticated user ID.

        Returns:
            The ID of the authenticated user

        Raises:
            AppException: If no user is authenticated
        """
        ...  # pragma: no cover


class UseCaseExecutionContext:
    """Default implementation of use case execution context."""

    def __init__(self, current_user: User):
        """Initialize execution context with current user.

        Args:
            current_user: The authenticated user making the request
        """
        self._current_user = current_user

    def get_current_user(self) -> User:
        """Get the current authenticated user."""
        return self._current_user

    def get_current_user_id(self) -> UserId:
        """Get the current authenticated user ID."""
        if self._current_user.id is None:
            from filomesa.domain.errors.codes import AuthErrorCode
            from filomesa.domain.errors.exceptions import AppException

            raise AppException(AuthErrorCode.USER_ID_MISSING)
        return self._current_user.id

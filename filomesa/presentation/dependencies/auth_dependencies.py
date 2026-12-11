"""Authentication and authorization dependencies."""

from typing import Any

from fastapi import Depends

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.auth import CurrentAuthContext, get_current_auth_context


class AccessControl:
    """Dependency class for role-based access control."""

    def __init__(self, permit: set[UserRole]) -> None:
        """Initialize access control with permitted roles.

        Args:
            permit: Set of roles that are permitted to access the endpoint
        """
        self.permit = permit

    async def __call__(self, current_auth: CurrentAuthContext = Depends(get_current_auth_context)) -> User:
        """Verify user has required role.

        Args:
            current_auth: Current authenticated context

        Returns:
            The authenticated user if authorized

        Raises:
            AppException: If user does not have required role
        """
        if current_auth.effective_role not in self.permit:
            raise AppException(AuthErrorCode.USER_INACTIVE, "Insufficient privileges")
        return current_auth.user


def require_admin() -> Any:
    """Dependency that requires admin role."""
    return AccessControl(permit={UserRole.ADMIN})

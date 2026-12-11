"""Common admin authentication functionality."""

from fastapi import Depends

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.presentation.api.auth import CurrentAuthContext, get_current_auth_context


async def get_current_admin_user(
    current_auth: CurrentAuthContext = Depends(get_current_auth_context),
) -> User:
    """Get current authenticated admin user from resolved bearer credentials or cookie credentials."""
    user = current_auth.user
    if current_auth.effective_role != UserRole.ADMIN:
        auth_error = AppException(AuthErrorCode.USER_INACTIVE, "Admin privileges required")
        raise ErrorHandler.to_http_exception(auth_error) from auth_error

    return user

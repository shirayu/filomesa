"""Shared auth-context fixtures for admin API tests."""

from filomesa.domain.entities.user import User
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext
from filomesa.usecase.auth.get_current_user import AuthMethod


def make_admin_api_auth_context(user: User) -> CurrentAuthContext:
    return CurrentAuthContext(
        user=user,
        auth_method=AuthMethod.SESSION,
        token_source=AuthTokenSource.HEADER,
        effective_role=user.role,
    )

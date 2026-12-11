"""Effective authorization role for authenticated credentials."""

from filomesa.domain.value_objects.user_role import UserRole


def effective_user_role(account_role: UserRole, api_key_scope: UserRole | None) -> UserRole:
    """Return the lower privilege held by the account and an optional API key."""
    if api_key_scope is None:
        return account_role
    if account_role == UserRole.USER or api_key_scope == UserRole.USER:
        return UserRole.USER
    return UserRole.ADMIN

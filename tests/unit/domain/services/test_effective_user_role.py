"""Tests for effective authorization role calculation."""

import pytest

from filomesa.domain.services.effective_user_role import effective_user_role
from filomesa.domain.value_objects.user_role import UserRole


@pytest.mark.parametrize(
    ("account_role", "api_key_scope", "expected"),
    [
        (UserRole.ADMIN, UserRole.ADMIN, UserRole.ADMIN),
        (UserRole.ADMIN, UserRole.USER, UserRole.USER),
        (UserRole.USER, UserRole.ADMIN, UserRole.USER),
        (UserRole.USER, UserRole.USER, UserRole.USER),
    ],
    ids=["admin-admin", "admin-user", "user-admin", "user-user"],
)
def test_api_key_effective_role_uses_lower_privilege(
    account_role: UserRole,
    api_key_scope: UserRole,
    expected: UserRole,
) -> None:
    assert effective_user_role(account_role, api_key_scope) == expected


@pytest.mark.parametrize("account_role", list(UserRole))
def test_session_effective_role_is_account_role(account_role: UserRole) -> None:
    assert effective_user_role(account_role, None) == account_role

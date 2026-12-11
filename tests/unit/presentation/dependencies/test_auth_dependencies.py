"""Tests for auth dependencies."""

from __future__ import annotations

import inspect

import pytest
from fastapi.params import Depends as DependsParam

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext, get_current_auth_context
from filomesa.presentation.dependencies.auth_dependencies import AccessControl, require_admin
from filomesa.usecase.auth.get_current_user import AuthMethod


@pytest.mark.asyncio
async def test_access_control_allows_permitted_user() -> None:
    """AccessControl should return the user when permitted."""
    user = User(username="admin", email=None, role=UserRole.ADMIN)
    access = AccessControl(permit={UserRole.ADMIN})

    result = await access(
        current_auth=CurrentAuthContext(
            user=user,
            auth_method=AuthMethod.SESSION,
            token_source=AuthTokenSource.HEADER,
            effective_role=user.role,
        )
    )

    assert result is user


@pytest.mark.asyncio
async def test_access_control_rejects_unpermitted_user() -> None:
    """AccessControl should raise when user role is not permitted."""
    user = User(username="user", email=None, role=UserRole.USER)
    access = AccessControl(permit={UserRole.ADMIN})

    with pytest.raises(AppException) as exc_info:
        await access(
            current_auth=CurrentAuthContext(
                user=user,
                auth_method=AuthMethod.SESSION,
                token_source=AuthTokenSource.HEADER,
                effective_role=user.role,
            )
        )

    assert exc_info.value.error_code is AuthErrorCode.USER_INACTIVE


def test_require_admin_returns_access_control() -> None:
    """require_admin should return AccessControl with admin permit set."""
    dependency = require_admin()

    assert isinstance(dependency, AccessControl)
    assert dependency.permit == {UserRole.ADMIN}


def test_access_control_uses_general_auth_dependency() -> None:
    """AccessControl should authorize the resolved context before returning its user."""
    parameter = inspect.signature(AccessControl.__call__).parameters["current_auth"]

    assert isinstance(parameter.default, DependsParam)
    assert parameter.default.dependency is get_current_auth_context

"""Tests for user use case dependency providers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from inspect import signature
from unittest.mock import MagicMock

import pytest

from filomesa.presentation.dependencies import user_usecase_dependencies as user_deps


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("getter_name", "usecase_attr", "args"),
    [
        (
            "get_user_domain_service",
            "UserDomainService",
            ("user_repository", "password_domain_service", "local_credentials"),
        ),
        ("get_create_user_usecase", "CreateUserUseCase", ("unit_of_work", "password_domain_service")),
        ("get_list_users_usecase", "ListUsersUseCase", ("user_domain_service",)),
        ("get_get_user_usecase", "GetUserUseCase", ("user_domain_service",)),
        ("get_update_user_usecase", "UpdateUserUseCase", ("unit_of_work", "password_domain_service")),
        ("get_delete_user_usecase", "DeleteUserUseCase", ("unit_of_work", "password_service", "storage")),
    ],
)
async def test_user_usecase_dependencies(
    monkeypatch: pytest.MonkeyPatch, getter_name: str, usecase_attr: str, args: tuple[str, ...]
) -> None:
    """User dependency providers should construct use cases with expected dependencies."""
    usecase_mock = MagicMock(return_value=object())
    monkeypatch.setattr(user_deps, usecase_attr, usecase_mock)

    kwargs: dict[str, object] = {name: object() for name in args}
    if getter_name in {"get_user_domain_service", "get_create_user_usecase", "get_update_user_usecase"}:
        kwargs["request"] = object()

    getter: Callable[..., Awaitable[object]] = getattr(user_deps, getter_name)
    result = await getter(**kwargs)

    usecase_mock.assert_called_once_with(*[kwargs[name] for name in args])
    assert result is usecase_mock.return_value


def test_delete_user_usecase_requires_public_runtime_write_provider() -> None:
    from fastapi.params import Depends

    from filomesa.presentation.dependencies.infrastructure_dependencies import get_public_runtime_write_unit_of_work

    dependency = signature(user_deps.get_delete_user_usecase).parameters["unit_of_work"].default

    assert isinstance(dependency, Depends)
    assert dependency.dependency is get_public_runtime_write_unit_of_work

"""Tests for authenticated-user self-service endpoints."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext
from filomesa.presentation.api.user_self_service import change_password, get_me, router, update_me
from filomesa.presentation.constants import APIRoute
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_change_password_usecase,
    get_get_current_user_usecase,
    get_update_profile_usecase,
)
from filomesa.presentation.schemas.requests.user_self_service import ChangePasswordRequest, UpdateMeRequest
from filomesa.usecase.auth import GetCurrentUserUseCase, GetCurrentUserUseCaseRequest, GetCurrentUserUseCaseResponse
from filomesa.usecase.auth.get_current_user import AuthMethod
from filomesa.usecase.user import (
    ChangePasswordUseCase,
    ChangePasswordUseCaseResponse,
    UpdateProfileUseCase,
    UpdateProfileUseCaseRequest,
    UpdateProfileUseCaseResponse,
)
from tests.auth_cookie_names import SESSION_COOKIE
from tests.settings_factory import make_test_settings


def _context(user_id: uuid.UUID) -> CurrentAuthContext:
    user = User(id=user_id, username="testuser", email="old@example.com")
    return CurrentAuthContext(
        user=user,
        auth_method=AuthMethod.SESSION,
        token_source=AuthTokenSource.COOKIE,
        effective_role=user.role,
        session_expires_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


def _password_client(auth_usecase: AsyncMock, password_usecase: AsyncMock) -> TestClient:
    app = FastAPI()
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    app.include_router(router)
    app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
    app.dependency_overrides[get_change_password_usecase] = lambda: password_usecase
    add_exception_handlers(app)
    return TestClient(app)


def _password_payload() -> dict[str, str]:
    return {"current_password": "CurrentPass123!", "new_password": "NewPassword456!"}


@pytest.mark.asyncio
async def test_update_me_uses_authenticated_principal_and_returns_updated_user() -> None:
    user_id = uuid.uuid4()
    usecase = AsyncMock(spec=UpdateProfileUseCase)
    usecase.execute.return_value = UpdateProfileUseCaseResponse(
        user=User(id=user_id, username="renamed", email="new@example.com")
    )

    result = await update_me(
        request=UpdateMeRequest(username="Renamed", email="new@example.com"),
        current_auth=_context(user_id),
        usecase=usecase,
    )

    assert result.id == user_id
    assert result.username == "renamed"
    request_arg = usecase.execute.await_args.args[0]
    assert request_arg.user_id == user_id
    assert not hasattr(request_arg, "id")


@pytest.mark.asyncio
async def test_api_key_effective_role_does_not_replace_saved_role_in_self_service_readback() -> None:
    user_id = uuid.uuid4()
    account_user = User(
        id=user_id,
        username="admin-owner",
        email="admin@example.com",
        role=UserRole.ADMIN,
    )
    current_auth = CurrentAuthContext(
        user=account_user,
        auth_method=AuthMethod.API_KEY,
        token_source=AuthTokenSource.HEADER,
        api_key_scope=UserRole.USER,
        effective_role=UserRole.USER,
    )
    update_usecase = AsyncMock(spec=UpdateProfileUseCase)
    update_usecase.execute.return_value = UpdateProfileUseCaseResponse(user=account_user)

    get_result = await get_me(current_auth=current_auth)
    put_result = await update_me(
        request=UpdateMeRequest(username="admin-owner", email="admin@example.com"),
        current_auth=current_auth,
        usecase=update_usecase,
    )

    assert get_result.role == UserRole.ADMIN
    assert put_result.role == UserRole.ADMIN
    update_request = update_usecase.execute.await_args.args[0]
    assert not hasattr(update_request, "role")


def test_api_key_cannot_update_profile_but_can_read_it() -> None:
    user_id = uuid.UUID("00000000-0000-0000-0000-000000000091")
    current_user = User(
        id=user_id,
        username="admin-owner",
        email="admin@example.com",
        role=UserRole.ADMIN,
    )
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    profile_usecase = AsyncMock(spec=UpdateProfileUseCase)

    async def resolve_api_key(_request: GetCurrentUserUseCaseRequest) -> GetCurrentUserUseCaseResponse:
        return GetCurrentUserUseCaseResponse(
            user=current_user,
            auth_method=AuthMethod.API_KEY,
            api_key_scope=UserRole.USER,
        )

    async def update_profile(request: UpdateProfileUseCaseRequest) -> UpdateProfileUseCaseResponse:
        nonlocal current_user
        current_user = User(
            id=user_id,
            username=request.username if request.username is not None else current_user.username,
            email=request.email,
            role=current_user.role,
        )
        return UpdateProfileUseCaseResponse(user=current_user)

    auth_usecase.execute.side_effect = resolve_api_key
    profile_usecase.execute.side_effect = update_profile

    app = FastAPI()
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    app.include_router(router)
    app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
    app.dependency_overrides[get_update_profile_usecase] = lambda: profile_usecase
    add_exception_handlers(app)

    with TestClient(app) as client:
        before = client.get(
            f"/api/users{APIRoute.USER_ME}",
            headers={"Authorization": "Bearer scoped-api-key"},
        )
        rejected = client.put(
            f"/api/users{APIRoute.USER_ME}",
            headers={"Authorization": "Bearer scoped-api-key"},
            json={"username": "renamed-admin", "email": "renamed@example.com"},
        )
        after = client.get(
            f"/api/users{APIRoute.USER_ME}",
            headers={"Authorization": "Bearer scoped-api-key"},
        )

    assert before.status_code == 200
    assert rejected.status_code == 401
    assert after.status_code == 200
    assert before.json()["role"] == "admin"
    assert after.json()["role"] == "admin"
    assert after.json()["username"] == "admin-owner"
    profile_usecase.execute.assert_not_awaited()
    assert auth_usecase.execute.await_count == 2


@pytest.mark.asyncio
async def test_change_password_does_not_return_secret_or_accept_target_id() -> None:
    user_id = uuid.uuid4()
    usecase = AsyncMock(spec=ChangePasswordUseCase)
    usecase.execute.return_value = ChangePasswordUseCaseResponse()

    result = await change_password(
        request=ChangePasswordRequest(
            current_password=SecretStr("CurrentPass123!"),
            new_password=SecretStr("NewPassword456!"),
        ),
        current_auth=_context(user_id),
        usecase=usecase,
    )

    assert result is None
    request_arg = usecase.execute.await_args.args[0]
    assert request_arg.user_id == user_id
    assert request_arg.current_password == "CurrentPass123!"
    assert request_arg.new_password == "NewPassword456!"
    assert "password" not in str(result)


def test_change_password_route_rejects_missing_session_before_resolving_or_mutating() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    password_usecase = AsyncMock(spec=ChangePasswordUseCase)

    with _password_client(auth_usecase, password_usecase) as client:
        response = client.put(f"/api/users{APIRoute.USER_ME_PASSWORD}", json=_password_payload())

    assert response.status_code == 401
    auth_usecase.execute.assert_not_awaited()
    password_usecase.execute.assert_not_awaited()


def test_change_password_route_rejects_api_key_before_resolving_or_mutating() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    password_usecase = AsyncMock(spec=ChangePasswordUseCase)

    with _password_client(auth_usecase, password_usecase) as client:
        response = client.put(
            f"/api/users{APIRoute.USER_ME_PASSWORD}",
            headers={"Authorization": "Bearer api-key"},
            json=_password_payload(),
        )

    assert response.status_code == 401
    auth_usecase.execute.assert_not_awaited()
    password_usecase.execute.assert_not_awaited()


def test_change_password_route_rejects_invalid_session_before_password_usecase() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.side_effect = AppException(AuthErrorCode.TOKEN_INVALID)
    password_usecase = AsyncMock(spec=ChangePasswordUseCase)

    with _password_client(auth_usecase, password_usecase) as client:
        response = client.put(
            f"/api/users{APIRoute.USER_ME_PASSWORD}",
            cookies={SESSION_COOKIE: "invalid-session"},
            json=_password_payload(),
        )

    assert response.status_code == 401
    auth_usecase.execute.assert_awaited_once()
    password_usecase.execute.assert_not_awaited()


def test_change_password_route_returns_business_auth_error_without_replaying_mutation() -> None:
    user_id = uuid.uuid4()
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(
        user=User(id=user_id, username="testuser", email="test@example.com"),
        auth_session_id=uuid.uuid4(),
    )
    password_usecase = AsyncMock(spec=ChangePasswordUseCase)
    password_usecase.execute.side_effect = AppException(AuthErrorCode.INVALID_CREDENTIALS)

    with _password_client(auth_usecase, password_usecase) as client:
        response = client.put(
            f"/api/users{APIRoute.USER_ME_PASSWORD}",
            cookies={SESSION_COOKIE: "valid-session"},
            json=_password_payload(),
        )

    assert response.status_code == 401
    auth_usecase.execute.assert_awaited_once()
    password_usecase.execute.assert_awaited_once()


def test_change_password_route_rejects_oversized_current_password() -> None:
    auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
    auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(
        user=User(id=uuid.uuid4(), username="testuser", email="test@example.com"),
        auth_session_id=uuid.uuid4(),
    )
    password_usecase = AsyncMock(spec=ChangePasswordUseCase)

    with _password_client(auth_usecase, password_usecase) as client:
        response = client.put(
            f"/api/users{APIRoute.USER_ME_PASSWORD}",
            cookies={SESSION_COOKIE: "valid-session"},
            json={"current_password": "x" * 129, "new_password": "NewPassword456!"},
        )

    assert response.status_code == 422
    password_usecase.execute.assert_not_awaited()

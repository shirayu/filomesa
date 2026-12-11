"""Tests for admin user management endpoints."""

import uuid
from datetime import UTC, datetime
from inspect import signature
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.params import Depends as DependsParam
from fastapi.routing import APIRoute as FastAPIRoute
from fastapi.testclient import TestClient
from pydantic import SecretStr

from filomesa.domain.constants import UserSettings
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.admin import users as admin_users
from filomesa.presentation.api.auth import get_current_auth_context
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_get_current_user_usecase,
    get_list_users_usecase,
    get_update_user_usecase,
)
from filomesa.presentation.schemas.requests.admin import CreateUserRequest, ResetUserPasswordRequest, UpdateUserRequest
from filomesa.usecase.auth import GetCurrentUserUseCase, GetCurrentUserUseCaseResponse
from filomesa.usecase.user import (
    CreateUserUseCase,
    CreateUserUseCaseRequest,
    CreateUserUseCaseResponse,
    DeleteUserUseCase,
    DeleteUserUseCaseRequest,
    DeleteUserUseCaseResponse,
    GetUserUseCase,
    GetUserUseCaseRequest,
    GetUserUseCaseResponse,
    ListUsersUseCase,
    ListUsersUseCaseRequest,
    ListUsersUseCaseResponse,
    UpdateUserUseCase,
    UpdateUserUseCaseRequest,
    UpdateUserUseCaseResponse,
)
from tests.settings_factory import make_test_settings
from tests.unit.presentation.api.admin.auth_context import make_admin_api_auth_context


def _sample_user(user_id: uuid.UUID | None = None, role: UserRole = UserRole.USER) -> User:
    return User(
        id=user_id or uuid.UUID("00000000-0000-0000-0000-000000000001"),
        username="testuser",
        email="test@example.com",
        role=role,
        is_active=True,
        created_at=datetime.now(UTC),
    )


class TestAdminListUsers:
    @pytest.mark.asyncio
    async def test_list_users_success(self) -> None:
        mock_usecase = AsyncMock(spec=ListUsersUseCase)
        users = [
            _sample_user(),
            _sample_user(uuid.UUID("00000000-0000-0000-0000-000000000002")),
        ]
        mock_usecase.execute.return_value = ListUsersUseCaseResponse(
            users=users,
            total=2,
            page=0,
            limit=2,
            total_pages=1,
        )

        result = await admin_users.list_users(page=0, limit=2, usecase=mock_usecase)

        assert len(result.users) == 2
        assert result.total == 2
        assert result.page == 0
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args[0][0]
        assert isinstance(request_arg, ListUsersUseCaseRequest)
        assert request_arg.page == 0
        assert request_arg.limit == 2

    @pytest.mark.asyncio
    async def test_list_users_propagates_error(self) -> None:
        mock_usecase = AsyncMock(spec=ListUsersUseCase)
        mock_usecase.execute.side_effect = RuntimeError("boom")

        with pytest.raises(RuntimeError):
            await admin_users.list_users(page=0, limit=1, usecase=mock_usecase)

    @staticmethod
    def _client(usecase: AsyncMock) -> TestClient:
        app = FastAPI()
        app.include_router(admin_users.router)
        admin = _sample_user(role=UserRole.ADMIN)
        app.dependency_overrides[get_current_auth_context] = lambda: make_admin_api_auth_context(admin)
        app.dependency_overrides[get_list_users_usecase] = lambda: usecase
        add_exception_handlers(app)
        return TestClient(app)

    @pytest.mark.parametrize(
        "params",
        [
            {"page": -1, "limit": 10},
            {"page": 0, "limit": 0},
            {"page": 0, "limit": -1},
            {"page": 0, "limit": UserSettings.MAX_USERS_PER_PAGE + 1},
        ],
    )
    def test_list_users_route_rejects_invalid_pagination(self, params: dict[str, int]) -> None:
        usecase = AsyncMock(spec=ListUsersUseCase)

        with self._client(usecase) as client:
            response = client.get(f"{APIPrefix.API}/admin{APIRoute.ADMIN_USERS}", params=params)

        assert response.status_code == 422
        assert response.json()["error_code"] == ValidationErrorCode.REQUEST_VALIDATION.value
        usecase.execute.assert_not_awaited()

    def test_list_users_route_accepts_max_limit_and_matches_metadata(self) -> None:
        usecase = AsyncMock(spec=ListUsersUseCase)
        max_limit = UserSettings.MAX_USERS_PER_PAGE
        usecase.execute.return_value = ListUsersUseCaseResponse(
            users=[],
            total=0,
            page=0,
            limit=max_limit,
            total_pages=0,
        )

        with self._client(usecase) as client:
            response = client.get(
                f"{APIPrefix.API}/admin{APIRoute.ADMIN_USERS}",
                params={"page": 0, "limit": max_limit},
            )

        assert response.status_code == 200
        body = response.json()
        assert body["limit"] == max_limit
        usecase.execute.assert_awaited_once()
        request_arg = usecase.execute.await_args[0][0]
        assert request_arg.limit == max_limit


class TestAdminCreateUser:
    @pytest.mark.asyncio
    async def test_create_user_success(self) -> None:
        mock_usecase = AsyncMock(spec=CreateUserUseCase)
        created_user = _sample_user(role=UserRole.ADMIN)
        created_user.expires_at = datetime(2030, 1, 1, tzinfo=UTC)
        mock_usecase.execute.return_value = CreateUserUseCaseResponse(user=created_user)

        request = CreateUserRequest(
            username="newuser",
            email="newuser@example.com",
            password=SecretStr("StrongPass123!"),
            role=UserRole.ADMIN,
            expires_at=created_user.expires_at,
        )

        result = await admin_users.create_user(request=request, usecase=mock_usecase)

        assert result.username == created_user.username
        assert result.role == created_user.role
        assert result.expires_at == created_user.expires_at
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args[0][0]
        assert isinstance(request_arg, CreateUserUseCaseRequest)
        assert request_arg.username == request.username
        assert request_arg.email == request.email
        assert request_arg.password == request.password.get_secret_value()
        assert request_arg.role == request.role
        assert request_arg.expires_at == request.expires_at

    @pytest.mark.asyncio
    async def test_create_user_propagates_app_exception(self) -> None:
        mock_usecase = AsyncMock(spec=CreateUserUseCase)
        mock_usecase.execute.side_effect = AppException(
            ValidationErrorCode.USER_ALREADY_EXISTS,
            "User already exists",
        )

        request = CreateUserRequest(
            username="existing",
            email="existing@example.com",
            password=SecretStr("StrongPass123!"),
            role=UserRole.USER,
        )

        with pytest.raises(AppException):
            await admin_users.create_user(request=request, usecase=mock_usecase)


class TestAdminGetUser:
    @pytest.mark.asyncio
    async def test_get_user_success(self) -> None:
        mock_usecase = AsyncMock(spec=GetUserUseCase)
        user_id = uuid.UUID("00000000-0000-0000-0000-000000000003")
        mock_usecase.execute.return_value = GetUserUseCaseResponse(user=_sample_user(user_id))

        result = await admin_users.get_user(user_id=user_id, usecase=mock_usecase)

        assert result.id == user_id
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args[0][0]
        assert isinstance(request_arg, GetUserUseCaseRequest)
        assert request_arg.user_id == user_id


class TestAdminUpdateUser:
    @pytest.mark.asyncio
    async def test_update_user_success(self) -> None:
        mock_usecase = AsyncMock(spec=UpdateUserUseCase)
        user_id = uuid.UUID("00000000-0000-0000-0000-000000000004")
        current_user = _sample_user(uuid.UUID("00000000-0000-0000-0000-000000000006"), role=UserRole.ADMIN)
        updated_user = _sample_user(user_id, role=UserRole.USER)
        updated_user.is_active = False
        mock_usecase.execute.return_value = UpdateUserUseCaseResponse(user=updated_user)

        request = UpdateUserRequest(
            username="updated",
            email="updated@example.com",
            role=UserRole.USER,
            is_active=False,
            expires_at=None,
        )

        result = await admin_users.update_user(
            user_id=user_id,
            request=request,
            current_user=current_user,
            usecase=mock_usecase,
        )

        assert result.is_active is False
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args[0][0]
        assert isinstance(request_arg, UpdateUserUseCaseRequest)
        assert request_arg.user_id == user_id
        assert request_arg.actor_user_id == current_user.id
        assert request_arg.password is None
        assert request_arg.username == request.username
        assert request_arg.email == request.email
        assert request_arg.role == request.role
        assert request_arg.is_active == request.is_active
        assert request_arg.expires_at is None
        assert request_arg.expires_at_provided is True


class TestAdminResetUserPassword:
    @staticmethod
    def _client(current_user: User, usecase: AsyncMock) -> TestClient:
        app = FastAPI()
        app.include_router(admin_users.router)
        app.dependency_overrides[get_current_auth_context] = lambda: make_admin_api_auth_context(current_user)
        app.dependency_overrides[get_update_user_usecase] = lambda: usecase
        add_exception_handlers(app)
        return TestClient(app)

    @staticmethod
    def _path(user_id: uuid.UUID) -> str:
        return f"/api/admin/users/{user_id}/password"

    @staticmethod
    def _auth_admission_client(auth_usecase: AsyncMock, usecase: AsyncMock) -> TestClient:
        app = FastAPI()
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        app.include_router(admin_users.router)
        app.dependency_overrides[get_get_current_user_usecase] = lambda: auth_usecase
        app.dependency_overrides[get_update_user_usecase] = lambda: usecase
        add_exception_handlers(app)
        return TestClient(app)

    def test_reset_user_password_router_returns_204_for_admin(self) -> None:
        usecase = AsyncMock(spec=UpdateUserUseCase)
        current_user = _sample_user(uuid.UUID("00000000-0000-0000-0000-000000000006"), role=UserRole.ADMIN)
        user_id = uuid.UUID("00000000-0000-0000-0000-000000000004")

        with self._client(current_user, usecase) as client:
            response = client.put(self._path(user_id), json={"password": "NewSecurePass123!"})

        assert response.status_code == 204
        usecase.execute.assert_awaited_once()

    def test_update_user_route_rejects_legacy_password_body(self) -> None:
        usecase = AsyncMock(spec=UpdateUserUseCase)
        current_user = _sample_user(role=UserRole.ADMIN)

        with self._client(current_user, usecase) as client:
            response = client.put(f"/api/admin/users/{uuid.uuid4()}", json={"password": "NewSecurePass123!"})

        assert response.status_code == 422
        usecase.execute.assert_not_awaited()

    def test_reset_user_password_router_rejects_non_admin(self) -> None:
        usecase = AsyncMock(spec=UpdateUserUseCase)
        current_user = _sample_user(role=UserRole.USER)

        with self._client(current_user, usecase) as client:
            response = client.put(self._path(uuid.uuid4()), json={"password": "NewSecurePass123!"})

        assert response.status_code == 403
        usecase.execute.assert_not_awaited()

    def test_reset_user_password_route_rejects_missing_session_before_auth_or_mutation(self) -> None:
        auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
        usecase = AsyncMock(spec=UpdateUserUseCase)

        with self._auth_admission_client(auth_usecase, usecase) as client:
            response = client.put(self._path(uuid.uuid4()), json={"password": "NewSecurePass123!"})

        assert response.status_code == 401
        auth_usecase.execute.assert_not_awaited()
        usecase.execute.assert_not_awaited()

    def test_reset_user_password_route_rejects_invalid_session_before_mutation(self) -> None:
        auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
        auth_usecase.execute.side_effect = AppException(AuthErrorCode.TOKEN_INVALID)
        usecase = AsyncMock(spec=UpdateUserUseCase)

        with self._auth_admission_client(auth_usecase, usecase) as client:
            response = client.put(
                self._path(uuid.uuid4()),
                headers={"Authorization": "Bearer invalid-session"},
                json={"password": "NewSecurePass123!"},
            )

        assert response.status_code == 401
        auth_usecase.execute.assert_awaited_once()
        usecase.execute.assert_not_awaited()

    def test_reset_user_password_route_rejects_authenticated_non_admin_before_mutation(self) -> None:
        auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
        auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=_sample_user(role=UserRole.USER))
        usecase = AsyncMock(spec=UpdateUserUseCase)

        with self._auth_admission_client(auth_usecase, usecase) as client:
            response = client.put(
                self._path(uuid.uuid4()),
                headers={"Authorization": "Bearer valid-session"},
                json={"password": "NewSecurePass123!"},
            )

        assert response.status_code == 403
        auth_usecase.execute.assert_awaited_once()
        usecase.execute.assert_not_awaited()

    def test_reset_user_password_route_accepts_authenticated_admin(self) -> None:
        auth_usecase = AsyncMock(spec=GetCurrentUserUseCase)
        auth_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=_sample_user(role=UserRole.ADMIN))
        usecase = AsyncMock(spec=UpdateUserUseCase)

        with self._auth_admission_client(auth_usecase, usecase) as client:
            response = client.put(
                self._path(uuid.uuid4()),
                headers={"Authorization": "Bearer valid-session"},
                json={"password": "NewSecurePass123!"},
            )

        assert response.status_code == 204
        auth_usecase.execute.assert_awaited_once()
        usecase.execute.assert_awaited_once()

    @pytest.mark.parametrize(
        "payload",
        [
            {"password": "weak"},
            {"password": "NewSecurePass123!", "role": "user"},
        ],
    )
    def test_reset_user_password_router_rejects_invalid_payload(self, payload: dict[str, str]) -> None:
        usecase = AsyncMock(spec=UpdateUserUseCase)
        current_user = _sample_user(role=UserRole.ADMIN)

        with self._client(current_user, usecase) as client:
            response = client.put(self._path(uuid.uuid4()), json=payload)

        assert response.status_code == 422
        usecase.execute.assert_not_awaited()

    @pytest.mark.parametrize(
        ("error", "expected_status"),
        [
            (AppException(ServerErrorCode.NOT_FOUND, "User not found"), 404),
            (AppException(AuthErrorCode.PASSWORD_SERVICE_BUSY), 429),
        ],
    )
    def test_reset_user_password_router_maps_usecase_errors(self, error: AppException, expected_status: int) -> None:
        usecase = AsyncMock(spec=UpdateUserUseCase)
        usecase.execute.side_effect = error
        current_user = _sample_user(role=UserRole.ADMIN)

        with self._client(current_user, usecase) as client:
            response = client.put(self._path(uuid.uuid4()), json={"password": "NewSecurePass123!"})

        assert response.status_code == expected_status
        usecase.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_reset_user_password_returns_no_content_and_propagates_actor_target_and_password(self) -> None:
        mock_usecase = AsyncMock(spec=UpdateUserUseCase)
        user_id = uuid.UUID("00000000-0000-0000-0000-000000000004")
        current_user = _sample_user(uuid.UUID("00000000-0000-0000-0000-000000000006"), role=UserRole.ADMIN)
        request = ResetUserPasswordRequest(password=SecretStr("NewSecurePass123!"))

        result = await admin_users.reset_user_password(
            user_id=user_id,
            request=request,
            current_user=current_user,
            usecase=mock_usecase,
        )

        assert result is None
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args.args[0]
        assert isinstance(request_arg, UpdateUserUseCaseRequest)
        assert request_arg.user_id == user_id
        assert request_arg.actor_user_id == current_user.id
        assert request_arg.password == "NewSecurePass123!"
        assert request_arg.username is None
        assert request_arg.email is None
        assert request_arg.role is None
        assert request_arg.is_active is None

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "error",
        [
            AppException(ServerErrorCode.NOT_FOUND, "User not found"),
            AppException(AuthErrorCode.PASSWORD_SERVICE_BUSY),
        ],
    )
    async def test_reset_user_password_propagates_not_found_and_busy_errors(self, error: AppException) -> None:
        mock_usecase = AsyncMock(spec=UpdateUserUseCase)
        mock_usecase.execute.side_effect = error

        with pytest.raises(AppException) as exc_info:
            await admin_users.reset_user_password(
                user_id=uuid.uuid4(),
                request=ResetUserPasswordRequest(password=SecretStr("NewSecurePass123!")),
                current_user=_sample_user(role=UserRole.ADMIN),
                usecase=mock_usecase,
            )

        assert exc_info.value is error

    def test_reset_user_password_is_admin_only_and_documents_expected_statuses(self) -> None:
        parameter = signature(admin_users.reset_user_password).parameters["current_user"]
        assert isinstance(parameter.default, DependsParam)
        assert isinstance(parameter.default.dependency, AccessControl)
        assert parameter.default.dependency.permit == {UserRole.ADMIN}

        routes = [route for route in admin_users.router.routes if isinstance(route, FastAPIRoute)]
        route = next(route for route in routes if route.path == f"{APIPrefix.API}/admin{APIRoute.ADMIN_USER_PASSWORD}")
        assert route.methods == {"PUT"}
        assert route.status_code == 204
        assert set(route.responses) == {401, 403, 404, 422, 429, 500}


class TestAdminDeleteUser:
    @pytest.mark.asyncio
    async def test_delete_user_success(self) -> None:
        mock_usecase = AsyncMock(spec=DeleteUserUseCase)
        user_id = uuid.UUID("00000000-0000-0000-0000-000000000005")
        current_user = _sample_user(uuid.UUID("00000000-0000-0000-0000-000000000007"), role=UserRole.ADMIN)
        mock_usecase.execute.return_value = DeleteUserUseCaseResponse(success=True)

        result = await admin_users.delete_user(user_id=user_id, current_user=current_user, usecase=mock_usecase)

        assert result is None
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args[0][0]
        assert isinstance(request_arg, DeleteUserUseCaseRequest)
        assert request_arg.user_id == user_id
        assert request_arg.actor_user_id == current_user.id

    def test_delete_user_is_registered_as_a_runtime_write_route(self) -> None:
        from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
        from filomesa.presentation.runtime_route_registration import registration_for_route

        route = next(
            route
            for route in admin_users.router.routes
            if isinstance(route, FastAPIRoute) and route.name == "delete_user"
        )

        registration = registration_for_route(route)

        assert registration is not None
        assert registration.endpoint_id is RuntimeEndpointId.ADMIN_USER_DELETE

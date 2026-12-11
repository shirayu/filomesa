"""Test to ensure all /api endpoints require authentication."""

from typing import TypeGuard

import pytest
from fastapi import FastAPI, HTTPException, status
from fastapi.routing import APIRoute
from starlette.requests import Request

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.admin.auth import get_current_admin_user
from filomesa.presentation.api.auth import (
    AuthTokenSource,
    CurrentAuthContext,
    get_current_user,
    get_current_user_auth_context,
)
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.usecase.auth.get_current_user import AuthMethod, GetCurrentUserUseCase
from tests.settings_factory import make_test_settings
from tests.unit.conftest import SampleUserFactory
from tests.unit.stubs.api_key_repositories import StubApiKeyRepository
from tests.unit.stubs.domain_services import (
    create_stub_api_key_domain_service,
    create_stub_auth_session_token_domain_service,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _make_request(*, authorization: str | None = None) -> Request:
    """Build a real Starlette Request carrying an optional Authorization header."""
    headers: list[tuple[bytes, bytes]] = []
    if authorization is not None:
        headers.append((b"authorization", authorization.encode()))
    return Request({"type": "http", "headers": headers})


def _make_get_current_user_usecase() -> GetCurrentUserUseCase:
    """Build the real GetCurrentUserUseCase wired to empty in-memory stub repositories,
    so any submitted token is genuinely looked up and rejected as invalid."""
    stub_uow = StubUnitOfWork()
    stub_api_key_repository = StubApiKeyRepository()
    return GetCurrentUserUseCase(
        user_by_id_query=stub_uow.user_by_id_query,
        api_key_domain_service=create_stub_api_key_domain_service(stub_api_key_repository, stub_uow.user),
        auth_session_token_domain_service=create_stub_auth_session_token_domain_service(),
        uow=stub_uow,
    )


def _is_string_set(value: object) -> TypeGuard[set[str]]:
    if not isinstance(value, set):
        return False
    return True


class TestAPIAuthenticationEnforcement:
    """Test class to ensure all /api endpoints require authentication."""

    def _create_test_app(self) -> FastAPI:
        """Create a test FastAPI app with API routers."""
        from fastapi import FastAPI

        from filomesa.presentation.api.admin.settings import router as admin_settings_router
        from filomesa.presentation.api.admin.users import router as admin_users_router
        from filomesa.presentation.api.chat_completions import router as chat_completions_router
        from filomesa.presentation.api.chat_messages import router as chat_messages_router
        from filomesa.presentation.api.chat_models import router as chat_models_router
        from filomesa.presentation.api.chat_sessions_detail import (
            router as chat_sessions_detail_router,
        )
        from filomesa.presentation.api.chat_sessions_list import router as chat_sessions_list_router
        from filomesa.presentation.api.status import router as status_router
        from filomesa.presentation.api.system_one import router as system_one_router

        # Create a minimal app just for route inspection
        app = FastAPI()
        app.dependency_overrides[get_settings] = lambda: make_test_settings()
        app.include_router(admin_users_router)
        app.include_router(admin_settings_router)
        app.include_router(chat_models_router)
        app.include_router(chat_completions_router)
        app.include_router(system_one_router)
        app.include_router(chat_sessions_list_router)
        app.include_router(chat_sessions_detail_router)
        app.include_router(chat_messages_router)
        app.include_router(status_router)
        return app

    @pytest.mark.asyncio
    async def test_all_api_endpoints_require_authentication(self) -> None:
        """Ensure all /api/* endpoints require authentication."""
        app = self._create_test_app()

        # Collect all /api routes
        api_routes: list[APIRoute] = []
        for route in app.routes:
            if isinstance(route, APIRoute) and route.path.startswith("/api"):
                api_routes.append(route)

        # Define allowed unauthenticated endpoints under /api (currently none)
        # This list can be modified in the future if specific endpoints need to be public
        allowed_unauthenticated_api_endpoints: set[str] = set()
        # Example: allowed_unauthenticated_api_endpoints = {'/api/health', '/api/version'}

        # Check each route has authentication dependency
        unauthenticated_routes: list[dict[str, object]] = []

        for route in api_routes:
            if route.path in allowed_unauthenticated_api_endpoints:
                # Skip explicitly allowed unauthenticated endpoints
                continue

            has_auth = self._check_route_has_authentication(route)
            if not has_auth:
                unauthenticated_routes.append({"path": route.path, "methods": route.methods, "name": route.name})

        # Assert no unauthenticated routes found
        if unauthenticated_routes:
            route_methods: list[list[str]] = []
            for route in unauthenticated_routes:
                methods = route["methods"]
                assert _is_string_set(methods)
                route_methods.append(sorted(methods))
            routes_info = "\n".join(
                f"- {route['path']} ({', '.join(methods)})"
                for route, methods in zip(unauthenticated_routes, route_methods, strict=True)
            )
            pytest.fail(
                f"Found /api endpoints without authentication:\n{routes_info}\n"
                f"All /api endpoints must require authentication for security.\n"
                f"If you need to add public endpoints, update the allowed_unauthenticated_api_endpoints set."
            )

    def _check_route_has_authentication(self, route: APIRoute) -> bool:
        """Check if a route has authentication dependency."""
        import inspect

        from fastapi import Depends

        from filomesa.presentation.dependencies.auth_dependencies import AccessControl

        # Check endpoint function dependencies
        if hasattr(route.endpoint, "__code__"):
            # Get function signature to check for authentication parameters
            sig = inspect.signature(route.endpoint)

            # Check for authentication-related parameters
            auth_param_names = {"current_user", "current_admin", "current_admin_user", "authenticated_user", "user"}

            for param_name, param in sig.parameters.items():
                # Check parameter name
                if param_name in auth_param_names:
                    return True

                # Check if parameter uses Depends() with authentication dependency
                if isinstance(param.default, type(Depends(lambda: None))):
                    if hasattr(param.default, "dependency"):
                        dep = param.default.dependency
                        # Check for AccessControl class
                        if isinstance(dep, AccessControl):
                            return True
                        dep_name = getattr(dep, "__name__", "")
                        if "get_current_user" in dep_name or "get_current_admin" in dep_name:
                            return True

        # Check route-level dependencies for authentication
        if route.dependencies:
            for dependency in route.dependencies:
                if isinstance(dependency, type(Depends(lambda: None))):
                    if hasattr(dependency, "dependency"):
                        dep = dependency.dependency
                        # Check for AccessControl class
                        if isinstance(dep, AccessControl):
                            return True
                        dep_name = getattr(dep, "__name__", "")
                        if "get_current_user" in dep_name or "get_current_admin" in dep_name:
                            return True

        return False

    @pytest.mark.asyncio
    async def test_specific_api_endpoints_have_authentication(self) -> None:
        """Test specific known /api endpoints have authentication."""
        app = self._create_test_app()

        # Known /api endpoints that must have authentication
        required_auth_endpoints = [
            "/api/status",
            "/api/admin/users",
            "/api/admin/settings",
        ]

        # Find these specific routes
        app_routes = {route.path: route for route in app.routes if isinstance(route, APIRoute)}

        for endpoint_path in required_auth_endpoints:
            if endpoint_path in app_routes:
                route = app_routes[endpoint_path]
                has_auth = self._check_route_has_authentication(route)
                assert has_auth, f"Endpoint {endpoint_path} must require authentication"

    @pytest.mark.asyncio
    async def test_get_current_user_rejects_missing_token(self) -> None:
        """A request with no Authorization header and no session cookie must be rejected
        with 401 TOKEN_MISSING, without ever invoking the user lookup use case."""
        request = _make_request(authorization=None)

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user_auth_context(
                request,
                settings=make_test_settings(),
                token=None,
                get_current_user_usecase=_make_get_current_user_usecase(),
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert isinstance(exc_info.value.__cause__, AppException)
        assert exc_info.value.__cause__.error_code == AuthErrorCode.TOKEN_MISSING

    @pytest.mark.asyncio
    async def test_get_current_user_rejects_invalid_token(self) -> None:
        """A syntactically-present but unknown bearer token must be rejected with 401
        TOKEN_INVALID by the real use case, not silently accepted."""
        request = _make_request(authorization="Bearer not-a-real-token")

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user_auth_context(
                request,
                settings=make_test_settings(),
                token="not-a-real-token",
                get_current_user_usecase=_make_get_current_user_usecase(),
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert isinstance(exc_info.value.__cause__, AppException)
        assert exc_info.value.__cause__.error_code == AuthErrorCode.TOKEN_INVALID

    @pytest.mark.asyncio
    async def test_get_current_admin_user_rejects_non_admin(self, sample_user_factory: SampleUserFactory) -> None:
        """get_current_admin_user must reject an authenticated non-admin user with 403,
        proving the role check actually runs rather than passing everyone through."""
        regular_user = sample_user_factory(role=UserRole.USER)
        current_auth = CurrentAuthContext(
            user=regular_user,
            auth_method=AuthMethod.SESSION,
            token_source=AuthTokenSource.HEADER,
            effective_role=regular_user.role,
        )

        with pytest.raises(HTTPException) as exc_info:
            await get_current_admin_user(current_auth=current_auth)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
        assert isinstance(exc_info.value.__cause__, AppException)
        assert exc_info.value.__cause__.error_code == AuthErrorCode.USER_INACTIVE

    @pytest.mark.asyncio
    async def test_get_current_user_passes_through_resolved_user(self, sample_user_factory: SampleUserFactory) -> None:
        """get_current_user must resolve to the authenticated context's actual user, not
        some other identity, once auth has already succeeded upstream."""
        authenticated_user = sample_user_factory(role=UserRole.USER)
        current_auth = CurrentAuthContext(
            user=authenticated_user,
            auth_method=AuthMethod.SESSION,
            token_source=AuthTokenSource.HEADER,
            effective_role=authenticated_user.role,
        )

        result = await get_current_user(current_auth=current_auth)

        assert result == authenticated_user

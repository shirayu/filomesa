"""Test to ensure /auth endpoints follow authentication requirements."""

import inspect

import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute


class TestAuthEndpointEnforcement:
    """Test class to ensure /auth endpoints follow authentication requirements."""

    def _create_test_app(self) -> FastAPI:
        """Create a test FastAPI app with auth routers."""
        from fastapi import FastAPI

        from filomesa.presentation.api.api_key_management import admin_router as admin_api_key_router
        from filomesa.presentation.api.api_key_management import router as api_key_router
        from filomesa.presentation.api.auth_sessions import router as auth_sessions_router
        from filomesa.presentation.api.session_auth import router as session_auth_router

        app = FastAPI()
        app.include_router(session_auth_router)
        app.include_router(auth_sessions_router)
        app.include_router(api_key_router)
        app.include_router(admin_api_key_router)
        return app

    def _collect_api_routes(self, app: FastAPI) -> list[APIRoute]:
        """Collect all APIRoute instances, traversing _IncludedRouter wrappers."""

        def _walk(routes: list[object]) -> list[APIRoute]:
            result: list[APIRoute] = []
            for r in routes:
                if isinstance(r, APIRoute):
                    result.append(r)
                # FastAPI wraps included routers in _IncludedRouter (no .routes attr)
                else:
                    inner = getattr(r, "original_router", None)
                    nested_routes = getattr(inner, "routes", None) if inner is not None else getattr(r, "routes", None)
                    if isinstance(nested_routes, list):
                        result.extend(_walk(list(nested_routes)))  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType] - FastAPI private router wrapper
            return result

        return _walk(list(app.router.routes))

    def _check_route_has_authentication(self, route: APIRoute) -> bool:
        """Check if a route has authentication dependency."""
        from fastapi import Depends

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
                        dep_name = getattr(param.default.dependency, "__name__", "")
                        if (
                            "get_current_user" in dep_name
                            or "get_current_admin" in dep_name
                            or "get_current_browser_session_auth_context" in dep_name
                        ):
                            return True

        # Check route-level dependencies for authentication (including AccessControl)
        if route.dependencies:
            for dependency in route.dependencies:
                if isinstance(dependency, type(Depends(lambda: None))):
                    if hasattr(dependency, "dependency"):
                        dep = dependency.dependency
                        dep_name = getattr(dep, "__name__", "")
                        # Check for direct auth dependencies
                        if (
                            "get_current_user" in dep_name
                            or "get_current_admin" in dep_name
                            or "get_current_browser_session_auth_context" in dep_name
                        ):
                            return True
                        # Check for AccessControl class
                        dep_class_name = getattr(type(dep), "__name__", "")
                        if dep_class_name == "AccessControl":
                            return True

        return False

    @pytest.mark.asyncio
    async def test_all_auth_endpoints_require_authentication_except_exceptions(self) -> None:
        """Ensure all /auth/* endpoints require authentication except explicitly allowed exceptions."""
        app = self._create_test_app()

        # Collect all /auth routes
        auth_routes: list[APIRoute] = []
        for route in self._collect_api_routes(app):
            if route.path.startswith("/auth"):
                auth_routes.append(route)

        # Define endpoints that intentionally do not use the current-user dependency.
        # /auth/refresh authenticates with the refresh token cookie inside the endpoint.
        auth_dependency_exempt_endpoints: set[str] = {
            "/auth/login",  # Required for initial authentication
            "/auth/csrf",  # Issues CSRF cookie before login; must be public
            "/auth/refresh",  # Browser refresh endpoint; requires filomesa_refresh_token cookie
        }

        # Check each route has authentication dependency (except allowed ones)
        unauthenticated_routes: list[dict[str, object]] = []

        for route in auth_routes:
            if route.path in auth_dependency_exempt_endpoints:
                # Skip endpoints that intentionally do not use current-user authentication dependency.
                continue

            has_auth = self._check_route_has_authentication(route)
            if not has_auth:
                unauthenticated_routes.append({"path": route.path, "methods": route.methods, "name": route.name})

        # Assert no unexpected unauthenticated routes found
        if unauthenticated_routes:
            routes_info = "\n".join([f"- {route['path']} ({route['methods']})" for route in unauthenticated_routes])
            pytest.fail(
                f"Found /auth endpoints without authentication dependency:\n{routes_info}\n"
                f"All /auth endpoints except the explicit exemption set must require authentication.\n"
                f"If you need to add public endpoints, update the allowed_unauthenticated_auth_endpoints set."
            )

    @pytest.mark.asyncio
    async def test_refresh_endpoint_uses_refresh_cookie_authentication(self) -> None:
        """Refresh endpoint must authenticate with refresh cookie and reject Bearer/API key refresh."""
        from filomesa.presentation.api.session_auth import refresh_token

        refresh_source = inspect.getsource(refresh_token)

        assert "AuthCookieName.REFRESH_TOKEN" in refresh_source
        assert 'request.headers.get("authorization")' in refresh_source
        assert "TOKEN_MISSING" in refresh_source
        assert "RefreshTokenUseCaseRequest" in refresh_source

    @pytest.mark.asyncio
    async def test_login_endpoint_does_not_require_authentication(self) -> None:
        """Ensure login endpoint does not require authentication."""
        app = self._create_test_app()

        login_route: APIRoute | None = None
        logout_route: APIRoute | None = None

        for route in self._collect_api_routes(app):
            if route.path == "/auth/login":
                login_route = route
            elif route.path == "/auth/logout":
                logout_route = route

        assert login_route is not None, "Login endpoint /auth/login should exist"
        assert logout_route is not None, "Logout endpoint /auth/logout should exist"

        # Login should not require authentication (it's how you get authenticated)
        login_has_auth = self._check_route_has_authentication(login_route)
        assert not login_has_auth, "Login endpoint should not require authentication"

        # Logout must now require authentication (server-side token invalidation)
        logout_has_auth = self._check_route_has_authentication(logout_route)
        assert logout_has_auth, "Logout endpoint must require authentication to invalidate tokens server-side"

    @pytest.mark.asyncio
    async def test_specific_auth_endpoints_have_authentication(self) -> None:
        """Test specific known /auth endpoints have authentication."""
        app = self._create_test_app()

        # Known /auth endpoints that must have authentication
        required_auth_endpoints = [
            "/api/users/me",
            "/auth/keys",
            "/api/admin/keys",
            "/auth/keys/scopes",
        ]

        # Find these specific routes
        app_routes = {route.path: route for route in self._collect_api_routes(app)}

        for endpoint_path in required_auth_endpoints:
            if endpoint_path in app_routes:
                route = app_routes[endpoint_path]
                has_auth = self._check_route_has_authentication(route)
                assert has_auth, f"Endpoint {endpoint_path} must require authentication"

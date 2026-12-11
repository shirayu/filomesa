"""Test CORS configuration validation and security."""

from collections.abc import Mapping
from typing import Any, Protocol, TypeGuard

import pytest
from fastapi import FastAPI
from httpx2 import Response

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.settings import CorsSettings
from tests.factories import make_http_test_client
from tests.settings_factory import make_test_settings

EXPECTED_CORS_ORIGINS = [
    "http://localhost:3000",
    "http://localhost:8000",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:5173",
]


def _is_string_list(value: object) -> TypeGuard[list[str]]:
    if not isinstance(value, list):
        return False
    return True


EXPECTED_PREFLIGHT_METHODS = "DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT, QUERY"


async def _noop_recovery_sweep_runner(app: object) -> None:
    del app


class HttpTestClientProtocol(Protocol):
    """Typed subset of TestClient used by these tests."""

    def options(self, url: str, *, headers: Mapping[str, str] | None = None) -> Response: ...  # pragma: no cover


def _get_middleware_name(middleware: Any) -> str:
    """Return middleware class name with safe typing for pyright."""
    middleware_cls = middleware.cls
    assert isinstance(middleware_cls, type)
    return middleware_cls.__name__


class TestCORSValidation:
    """Test CORS configuration for security and functionality."""

    @pytest.fixture
    def test_app(self) -> FastAPI:
        """Create test FastAPI app with CORS configuration."""

        from filomesa.infrastructure.server.factory import create_app

        # Create test settings with CORS configuration
        settings = make_test_settings(host="127.0.0.1", port=8000)
        settings = settings.model_copy(
            update={
                "cors": CorsSettings(
                    origins=["http://localhost:3000"],  # Test with known origin
                    credentials=True,
                    methods=["*"],
                    headers=["*"],
                )
            }
        )

        from filomesa.presentation.config_factory import (
            create_api_routing_config,
            create_app_info,
            create_static_file_paths,
        )

        app = create_app(
            settings=settings,
            dev_frontend_ports=[3000, 5173],
            dev_hosts=["localhost", "127.0.0.1"],
            app_info=create_app_info(),
            static_file_paths=create_static_file_paths(),
            api_routing_config=create_api_routing_config(),
            recovery_sweep_runner=_noop_recovery_sweep_runner,
        )
        return app

    @pytest.fixture
    def client(self, test_app: FastAPI) -> HttpTestClientProtocol:
        """Create test client."""
        return make_http_test_client(test_app)

    def test_cors_middleware_configuration(self, test_app: FastAPI) -> None:
        """Test that CORS middleware is properly configured in the app."""
        # Check if CORSMiddleware is added to the app
        middleware_classes = [_get_middleware_name(middleware) for middleware in test_app.user_middleware]

        # CORSMiddleware can be from either fastapi or starlette
        cors_middleware_names = ["CORSMiddleware"]

        has_cors = any(name in cors_middleware_names for name in middleware_classes)
        assert has_cors, f"CORSMiddleware should be configured. Found: {middleware_classes}"

    def test_cors_configuration_values(self, test_app: FastAPI) -> None:
        """CORS middleware receives the configured, non-wildcard security contract."""
        cors_middleware = next(
            middleware
            for middleware in test_app.user_middleware
            if _get_middleware_name(middleware) == "CORSMiddleware"
        )

        assert cors_middleware.kwargs["allow_origins"] == EXPECTED_CORS_ORIGINS
        assert cors_middleware.kwargs["allow_credentials"] is True
        assert cors_middleware.kwargs["allow_methods"] == ["*"]
        assert cors_middleware.kwargs["allow_headers"] == ["*"]

    def test_cors_rejects_wildcard_origin_with_credentials(self) -> None:
        """Credentialed CORS must not allow wildcard origins."""
        from filomesa.infrastructure.server.middleware import add_cors_middleware

        settings = make_test_settings(host="127.0.0.1", port=8000)
        settings = settings.model_copy(
            update={
                "cors": CorsSettings.model_construct(
                    origins=["*"],
                    credentials=True,
                    methods=["*"],
                    headers=["*"],
                )
            }
        )

        with pytest.raises(AppException, match="wildcard origin") as exc_info:
            add_cors_middleware(FastAPI(), settings, [], [])
        assert exc_info.value.error_code is ServerErrorCode.CONFIGURATION_ERROR

    def test_cors_uses_configured_methods_and_headers(self) -> None:
        """CORS middleware should use configured methods and headers."""
        from filomesa.infrastructure.server.middleware import add_cors_middleware

        settings = make_test_settings(host="127.0.0.1", port=8000)
        settings = settings.model_copy(
            update={
                "cors": CorsSettings(
                    origins=["http://localhost:3000"],
                    credentials=True,
                    methods=["GET", "POST"],
                    headers=["Authorization", "Content-Type", "X-CSRF-Token"],
                )
            }
        )

        app = FastAPI()
        add_cors_middleware(app, settings, [], [])
        middleware = app.user_middleware[0]

        allow_headers = middleware.kwargs["allow_headers"]
        assert _is_string_list(allow_headers)

        assert middleware.kwargs["allow_methods"] == ["GET", "POST"]
        assert allow_headers == ["Authorization", "Content-Type", "X-CSRF-Token"]

    def test_cors_allowed_methods(self, client: HttpTestClientProtocol) -> None:
        """Test that necessary HTTP methods are allowed."""
        # Test with preflight request headers
        headers = {
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization",
        }
        response = client.options("/", headers=headers)

        allowed_methods = (
            response.headers.get("access-control-allow-methods")
            or response.headers.get("Access-Control-Allow-Methods")
            or ""
        )

        assert response.status_code == 200
        assert allowed_methods == EXPECTED_PREFLIGHT_METHODS

    def test_cors_allowed_headers(self, client: HttpTestClientProtocol) -> None:
        """Test that necessary headers are allowed."""
        headers = {
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        }
        response = client.options("/", headers=headers)

        allowed_headers = (
            response.headers.get("access-control-allow-headers")
            or response.headers.get("Access-Control-Allow-Headers")
            or ""
        )

        assert response.status_code == 200
        assert allowed_headers.lower() == "authorization, content-type"

    def test_cors_dynamic_origin_generation(self, client: HttpTestClientProtocol) -> None:
        """Test that CORS origins are dynamically generated correctly."""
        # This tests the dynamic origin generation logic
        # Test with localhost variations that should be automatically added
        test_origins = [
            "http://localhost:8000",  # Server port
            "http://127.0.0.1:8000",  # Server port with IP
            "http://localhost:3000",  # Common React dev port
            "http://localhost:5173",  # Common Vite dev port
        ]

        for origin in test_origins:
            headers = {"Origin": origin, "Access-Control-Request-Method": "POST"}
            response = client.options("/api/status", headers=headers)

            cors_origin = response.headers.get("access-control-allow-origin")
            assert cors_origin == origin, f"Origin {origin} should be allowed explicitly"

    def test_cors_security_validation(self, client: HttpTestClientProtocol) -> None:
        """Test CORS security - reject unknown origins appropriately."""
        # Test with potentially malicious origins
        suspicious_origins = [
            "http://evil-site.invalid",
            "https://attacker.example.com",
            "null",  # Sometimes used in attacks
        ]

        for origin in suspicious_origins:
            headers = {"Origin": origin, "Access-Control-Request-Method": "POST"}
            response = client.options("/api/status", headers=headers)

            cors_origin = response.headers.get("access-control-allow-origin")

            assert response.status_code == 400
            assert cors_origin is None, f"Unknown origin {origin} must not be allowed"

    def test_cors_preflight_handling(self, client: HttpTestClientProtocol) -> None:
        """Test CORS preflight request handling."""
        headers = {
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization, content-type",
        }

        response = client.options("/api/status", headers=headers)

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert response.headers["access-control-allow-credentials"] == "true"
        assert response.headers["access-control-allow-methods"] == EXPECTED_PREFLIGHT_METHODS
        assert response.headers["access-control-allow-headers"].lower() == "authorization, content-type"

    def test_cors_configuration_security_assessment(self, client: HttpTestClientProtocol) -> None:
        """Credentialed CORS responses must not grant a wildcard origin or TRACE."""
        headers = {
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        }
        response = client.options("/api/status", headers=headers)

        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert response.headers["access-control-allow-origin"] != "*"
        assert response.headers["access-control-allow-credentials"] == "true"
        assert "TRACE" not in response.headers["access-control-allow-methods"]

    def test_cors_development_vs_production_settings(self, client: HttpTestClientProtocol) -> None:
        """Development origins remain explicitly enumerated, not wildcard-enabled."""
        headers = {
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        }
        response = client.options("/api/status", headers=headers)

        cors_origin = response.headers.get("access-control-allow-origin")

        assert response.status_code == 200
        assert cors_origin == "http://localhost:5173"
        assert cors_origin != "*"

"""Tests for APIRoutingConfig."""

from filomesa.infrastructure.config.routing_config import APIRoutingConfig


class TestAPIRoutingConfig:
    """Test APIRoutingConfig class."""

    def test_is_api_path_with_prefix(self) -> None:
        """Should return True for paths starting with API prefix."""
        config = APIRoutingConfig(
            auth_prefix="/auth",
            api_prefix="/api",
            favicon_endpoint="/favicon.ico",
            robots_endpoint="/robots.txt",
            manifest_endpoint="/manifest.json",
            openapi_endpoint="/openapi.json",
            docs_endpoint="/docs",
            redoc_endpoint="/redoc",
        )

        assert config.is_api_path("/api/users") is True
        assert config.is_api_path("/api/sessions") is True
        assert config.is_api_path("/auth/login") is True
        assert config.is_api_path("/api/models") is True

    def test_is_api_path_with_exact_endpoint(self) -> None:
        """Should return True for exact static endpoints."""
        config = APIRoutingConfig(
            auth_prefix="/auth",
            api_prefix="/api",
            favicon_endpoint="/favicon.ico",
            robots_endpoint="/robots.txt",
            manifest_endpoint="/manifest.json",
            openapi_endpoint="/openapi.json",
            docs_endpoint="/docs",
            redoc_endpoint="/redoc",
        )

        assert config.is_api_path("/favicon.ico") is True
        assert config.is_api_path("/robots.txt") is True
        assert config.is_api_path("/openapi.json") is True

    def test_is_api_path_returns_false_for_static(self) -> None:
        """Should return False for non-API paths."""
        config = APIRoutingConfig(
            auth_prefix="/auth",
            api_prefix="/api",
            favicon_endpoint="/favicon.ico",
            robots_endpoint="/robots.txt",
            manifest_endpoint="/manifest.json",
            openapi_endpoint="/openapi.json",
            docs_endpoint="/docs",
            redoc_endpoint="/redoc",
        )

        assert config.is_api_path("/static/app.js") is False
        assert config.is_api_path("/index.html") is False
        assert config.is_api_path("/assets/logo.png") is False

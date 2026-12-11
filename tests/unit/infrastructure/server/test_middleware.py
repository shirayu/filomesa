"""Tests for server middleware functions."""

from starlette.middleware.gzip import GZipMiddleware

from filomesa.infrastructure.config.settings import ApiSettings, CorsSettings
from filomesa.infrastructure.server.middleware import (
    add_compression_middleware,
    add_cors_middleware,
    generate_cors_origins,
)


class TestAddCorsMiddleware:
    """Test CORS middleware configuration."""

    def test_add_cors_middleware_with_host_0_0_0_0(self) -> None:
        """Should add 0.0.0.0 to hosts when host is 0.0.0.0."""
        from unittest.mock import MagicMock

        app = MagicMock()
        settings = MagicMock()
        settings.api = ApiSettings(host="0.0.0.0", port=8080)
        settings.cors = CorsSettings(
            origins=["http://example.com"],
            credentials=True,
            methods=["*"],
            headers=["*"],
        )

        # Call the function
        add_cors_middleware(app, settings, dev_frontend_ports=[3000], dev_hosts=["localhost"])

        # Verify CORS middleware was added
        app.add_middleware.assert_called_once()
        call_args = app.add_middleware.call_args

        # Check that origins were properly configured
        origins = call_args[1]["allow_origins"]
        assert "http://localhost:8080" in origins
        assert "http://localhost:3000" in origins

    def test_add_cors_middleware_without_special_host(self) -> None:
        """Should not add 0.0.0.0 when host is not 0.0.0.0."""
        from unittest.mock import MagicMock

        app = MagicMock()
        settings = MagicMock()
        settings.api = ApiSettings(host="localhost", port=8080)
        settings.cors = CorsSettings(origins=[], credentials=True, methods=["*"], headers=["*"])

        add_cors_middleware(app, settings, dev_frontend_ports=[3000], dev_hosts=[])

        app.add_middleware.assert_called_once()


class TestAddCompressionMiddleware:
    """Test response compression configuration."""

    def test_add_compression_middleware_uses_size_threshold(self) -> None:
        """Compression should skip small responses to avoid overhead."""
        from unittest.mock import MagicMock

        app = MagicMock()

        add_compression_middleware(app)

        app.add_middleware.assert_called_once_with(GZipMiddleware, minimum_size=1000)


class TestGenerateCorsOrigins:
    """Test origin generation details and duplicate handling."""

    def test_generate_cors_origins_skips_existing_current_port_origin(self) -> None:
        """Existing current-port origin should not be duplicated."""
        from unittest.mock import MagicMock

        settings = MagicMock()
        settings.api = ApiSettings(host="localhost", port=8080)
        settings.cors = CorsSettings(
            origins=["http://localhost:8080"],
            credentials=True,
            methods=["*"],
            headers=["*"],
        )

        origins = generate_cors_origins(
            settings=settings,
            dev_frontend_ports=[3000],
            dev_hosts=["localhost"],
        )

        assert origins.count("http://localhost:8080") == 1
        assert "http://localhost:3000" in origins


class TestDefaultTrustedOrigins:
    """Default configuration must not trust anything beyond the same origin."""

    def test_default_cors_settings_have_no_origins(self) -> None:
        from filomesa.domain.value_objects.system_config import CorsSettings as DomainCorsSettings

        assert DomainCorsSettings().origins == []

    def test_default_configuration_trusts_no_extra_origins_on_wildcard_bind(self) -> None:
        from unittest.mock import MagicMock

        settings = MagicMock()
        settings.api = ApiSettings(host="0.0.0.0", port=8080)
        settings.cors = CorsSettings(origins=[], credentials=True, methods=["*"], headers=["*"])

        origins = generate_cors_origins(settings=settings, dev_frontend_ports=[], dev_hosts=[])

        assert origins == []

    def test_dev_hosts_and_ports_are_still_trusted_when_explicit(self) -> None:
        from unittest.mock import MagicMock

        settings = MagicMock()
        settings.api = ApiSettings(host="0.0.0.0", port=8080)
        settings.cors = CorsSettings(origins=[], credentials=True, methods=["*"], headers=["*"])

        origins = generate_cors_origins(settings=settings, dev_frontend_ports=[3000], dev_hosts=["localhost"])

        assert origins == ["http://localhost:8080", "http://localhost:3000"]

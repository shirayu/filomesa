"""Test essential security headers for clickjacking protection."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response

from tests.settings_factory import make_test_settings


async def _noop_recovery_sweep_runner(app: object) -> None:
    del app


class HttpTestClientProtocol(Protocol):
    """Typed subset of TestClient used by these tests."""

    def get(self, url: str, *, headers: Mapping[str, str] | None = None) -> Response: ...  # pragma: no cover


def _create_test_client(app: FastAPI) -> HttpTestClientProtocol:
    return TestClient(app)


class TestEssentialSecurityHeaders:
    """Test essential security headers that protect against common attacks."""

    @pytest.fixture
    def test_app(self, tmp_path: Path) -> FastAPI:
        """Create test FastAPI app backed by a fixture dist dir.

        Uses a fixture-owned dist directory (rather than the real build output) so these
        tests exercise the SPA fallback routing logic without depending on the frontend
        having been built in this test run's environment.
        """

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.factory import create_app
        from filomesa.presentation.config_factory import create_api_routing_config, create_app_info

        settings = make_test_settings(host="127.0.0.1", port=8000)

        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()
        index_path = dist_dir / "index.html"
        index_path.write_text("<html><body>test spa index</body></html>", encoding="utf-8")
        manifest_path = dist_dir / "manifest.json"
        manifest_path.write_text('{"name": "test"}', encoding="utf-8")

        app = create_app(
            settings=settings,
            dev_frontend_ports=[],
            dev_hosts=[],
            app_info=create_app_info(),
            static_file_paths=StaticFilePaths(
                dist_dir=dist_dir,
                index_html=index_path,
                manifest_json=manifest_path,
            ),
            api_routing_config=create_api_routing_config(),
            recovery_sweep_runner=_noop_recovery_sweep_runner,
        )

        return app

    @pytest.fixture
    def client(self, test_app: FastAPI) -> HttpTestClientProtocol:
        """Create test client."""
        return _create_test_client(test_app)

    def test_content_security_policy_header_presence(self, client: HttpTestClientProtocol) -> None:
        """Test if Content-Security-Policy header is present in responses."""
        # Test a route that doesn't require database
        response = client.get("/auth/login")

        # Check if Content-Security-Policy header exists
        csp_header = response.headers.get("Content-Security-Policy")
        assert csp_header is not None, "Content-Security-Policy header should be present"

        # Verify it contains frame-ancestors directive for clickjacking protection
        assert "frame-ancestors" in csp_header, "CSP should contain frame-ancestors directive"

    def test_x_content_type_options_header_presence(self, client: HttpTestClientProtocol) -> None:
        """Test if X-Content-Type-Options header is present in responses."""
        # Test a route that doesn't require database
        response = client.get("/auth/login")

        # Check if X-Content-Type-Options header exists
        x_content_type_options = response.headers.get("X-Content-Type-Options")
        assert x_content_type_options is not None, "X-Content-Type-Options header should be present"
        assert x_content_type_options == "nosniff", "X-Content-Type-Options should be 'nosniff'"

    def test_referrer_policy_header_presence(self, client: HttpTestClientProtocol) -> None:
        """Test if Referrer-Policy header is present in responses."""
        # Test a route that doesn't require database
        response = client.get("/auth/login")

        # Check if Referrer-Policy header exists
        referrer_policy = response.headers.get("Referrer-Policy")
        assert referrer_policy is not None, "Referrer-Policy header should be present"
        assert referrer_policy == "strict-origin-when-cross-origin", (
            "Referrer-Policy should be 'strict-origin-when-cross-origin'"
        )

    def test_clickjacking_protection_status(self, client: HttpTestClientProtocol) -> None:
        """Overall assessment of clickjacking protection status."""
        # Test an endpoint that works without database
        response = client.get("/auth/login")

        # Check for CSP frame-ancestors directive
        csp_header = response.headers.get("Content-Security-Policy")
        assert csp_header is not None, "CSP header should be present"
        assert "frame-ancestors" in csp_header, (
            "CSP should contain frame-ancestors directive for clickjacking protection"
        )

    def test_security_headers_comprehensive_check(self, client: HttpTestClientProtocol) -> None:
        """Comprehensive check of all security headers implementation."""
        response = client.get("/auth/login")
        headers = response.headers

        # Check for implemented security headers
        required_headers = {
            "Content-Security-Policy": "CSP should be present",
            "X-Content-Type-Options": "X-Content-Type-Options should be present",
            "Referrer-Policy": "Referrer-Policy should be present",
        }

        for header, error_msg in required_headers.items():
            assert header in headers, error_msg

        # Check values
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "frame-ancestors" in headers["Content-Security-Policy"]
        assert "img-src 'self' data: blob:" in headers["Content-Security-Policy"]
        assert "img-src 'self' data: https:" not in headers["Content-Security-Policy"]
        assert " http: " not in f" {headers['Content-Security-Policy']} "

        # Note: Production security check skipped in tests
        # Production deployment uses docs_url=None, redoc_url=None

    def test_static_files_security_headers(self, client: HttpTestClientProtocol) -> None:
        """Test that static files also have security headers."""
        # Test main page (SPA index) - this should have security headers
        response = client.get("/")

        # Check that security headers are present on static/SPA content
        headers = response.headers
        assert "Content-Security-Policy" in headers, "Static files should have CSP header"
        assert "X-Content-Type-Options" in headers, "Static files should have X-Content-Type-Options header"
        assert "Referrer-Policy" in headers, "Static files should have Referrer-Policy header"

        # Verify values
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "frame-ancestors" in headers["Content-Security-Policy"]

    def test_assets_security_headers(self, client: HttpTestClientProtocol) -> None:
        """Test that asset files also have security headers."""
        # A non-existent asset path falls through the SPA middleware to the index.html
        # fallback (see _build_spa_dispatch in static_files.py), so this must return 200
        # with the SPA index, not a bare "not bypassed" allowance of 200 or 404.
        response = client.get("/assets/nonexistent.js")

        assert response.status_code == 200, "Nonexistent assets should fall back to the SPA index"

        headers = response.headers
        assert "Content-Security-Policy" in headers, "Assets should have CSP header"
        assert "X-Content-Type-Options" in headers, "Assets should have X-Content-Type-Options header"
        assert "Referrer-Policy" in headers, "Assets should have Referrer-Policy header"

        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "frame-ancestors" in headers["Content-Security-Policy"]

    def _check_production_security_settings(self, client: HttpTestClientProtocol) -> None:
        """Check production-specific security settings."""
        production_issues: list[str] = []

        # Check if admin documentation endpoints are accessible
        admin_endpoints = ["/docs", "/redoc"]
        for endpoint in admin_endpoints:
            try:
                response = client.get(endpoint)
                if response.status_code == 200:
                    production_issues.append(
                        f"Admin documentation endpoint {endpoint} is accessible. "
                        "Consider setting docs_url=None and redoc_url=None in production."
                    )
            except Exception:
                # Endpoint doesn't exist or causes error - this is good for production
                pass

        if production_issues:
            import warnings

            issue_text = "\n".join(f"- {issue}" for issue in production_issues)
            warnings.warn(
                f"Production security recommendations:\n{issue_text}",
                UserWarning,
                stacklevel=3,
            )


class TestStaticFilePathConfiguration:
    """Regression tests for StaticFilePaths path handling."""

    def test_static_file_paths_are_path_objects(self) -> None:
        """Ensure StaticFilePaths uses absolute Path objects."""
        from filomesa.presentation.config_factory import create_static_file_paths

        static_paths = create_static_file_paths()

        assert isinstance(static_paths.dist_dir, Path)
        assert isinstance(static_paths.index_html, Path)
        assert isinstance(static_paths.manifest_json, Path)
        assert static_paths.dist_dir.is_absolute()
        assert static_paths.dist_dir.name == "dist"
        assert static_paths.index_html == static_paths.dist_dir / "index.html"
        assert static_paths.manifest_json == static_paths.dist_dir / "manifest.json"

    def test_static_file_routes_with_path_objects(self, tmp_path: Path) -> None:
        """Verify static file routes serve files when configured with Path objects."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_spa_middleware, add_static_file_routes
        from filomesa.presentation.config_factory import create_api_routing_config

        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()

        manifest_content = '{"name": "test"}'
        index_content = "<html>index</html>"

        manifest_path = dist_dir / "manifest.json"
        manifest_path.write_text(manifest_content, encoding="utf-8")
        (dist_dir / "robots.txt").write_text("User-agent: *\nDisallow: ", encoding="utf-8")
        (dist_dir / "favicon.ico").write_bytes(b"fake-ico")
        index_path = dist_dir / "index.html"
        index_path.write_text(index_content, encoding="utf-8")

        static_paths = StaticFilePaths(
            dist_dir=dist_dir,
            index_html=index_path,
            manifest_json=manifest_path,
        )

        settings = make_test_settings(host="127.0.0.1", port=8000, hsts_enabled=True)
        api_routing_config = create_api_routing_config()

        app = FastAPI()
        add_static_file_routes(app.add_api_route, settings, static_paths, api_routing_config)
        add_spa_middleware(app, settings, static_paths, api_routing_config)

        client = _create_test_client(app)

        manifest_response = client.get(api_routing_config.manifest_endpoint)
        assert manifest_response.status_code == 200
        assert manifest_response.text == manifest_content

        robots_response = client.get(api_routing_config.robots_endpoint)
        assert robots_response.status_code == 200

        index_response = client.get("/")
        assert index_response.status_code == 200
        assert index_content in index_response.text

        for response in (manifest_response, robots_response, index_response):
            headers = response.headers
            assert headers["X-Content-Type-Options"] == "nosniff"
            assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
            assert "frame-ancestors" in headers["Content-Security-Policy"]
            assert headers["Strict-Transport-Security"] == "max-age=31536000"
            assert headers["Cross-Origin-Opener-Policy"] == "same-origin"
            # The exact value is owned by test_security_headers.py; here only wiring per response is checked.
            assert "camera=()" in headers["Permissions-Policy"]

    def test_static_file_routes_with_dev_docs_enabled(self, tmp_path: Path) -> None:
        """Verify static file routes use dev CSP policy when docs are enabled."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_static_file_routes
        from filomesa.presentation.config_factory import create_api_routing_config

        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()

        manifest_path = dist_dir / "manifest.json"
        manifest_path.write_text('{"name": "test"}', encoding="utf-8")

        static_paths = StaticFilePaths(
            dist_dir=dist_dir,
            index_html=dist_dir / "index.html",
            manifest_json=manifest_path,
        )

        settings = make_test_settings(host="127.0.0.1", port=8000)

        app = FastAPI()
        add_static_file_routes(
            app.add_api_route,
            settings,
            static_paths,
            create_api_routing_config(),
            enable_docs=True,
        )

        client = _create_test_client(app)
        response = client.get("/manifest.json")
        assert response.status_code == 200

        # Should use DEV_CSP_POLICY when enable_docs=True; the test settings derive the AWS bucket origin
        csp = response.headers["Content-Security-Policy"]
        assert "script-src 'self' 'unsafe-inline' 'unsafe-eval' https:" in csp
        assert "img-src 'self' data: blob: https://test-media.s3.amazonaws.com" in csp

    def test_static_file_csp_adds_http_delivery_origin_only_with_opt_in(self, tmp_path: Path) -> None:
        """Static responses add an HTTP delivery origin to img-src only under the explicit opt-in."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_static_file_routes
        from filomesa.presentation.config_factory import create_api_routing_config

        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()
        (dist_dir / "index.html").write_text("<html></html>", encoding="utf-8")
        manifest_path = dist_dir / "manifest.json"
        manifest_path.write_text('{"name": "test"}', encoding="utf-8")
        static_paths = StaticFilePaths(
            dist_dir=dist_dir, index_html=dist_dir / "index.html", manifest_json=manifest_path
        )

        def csp_for(*, allow_insecure_media_http: bool) -> str:
            settings = make_test_settings(host="127.0.0.1", port=8000)
            settings.security_headers.media_delivery_origin = "http://seaweedfs:8333"
            settings.security_headers.allow_insecure_media_http = allow_insecure_media_http
            app = FastAPI()
            add_static_file_routes(app.add_api_route, settings, static_paths, create_api_routing_config())
            return _create_test_client(app).get("/manifest.json").headers["Content-Security-Policy"]

        assert "http://seaweedfs:8333" not in csp_for(allow_insecure_media_http=False)
        assert "img-src 'self' data: blob: http://seaweedfs:8333" in csp_for(allow_insecure_media_http=True)

    def test_static_file_not_found(self, tmp_path: Path) -> None:
        """Test that non-existent static files return 404."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_static_file_routes
        from filomesa.presentation.config_factory import create_api_routing_config

        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()

        static_paths = StaticFilePaths(
            dist_dir=dist_dir,
            index_html=dist_dir / "index.html",
            manifest_json=dist_dir / "manifest.json",  # Does not exist
        )

        settings = make_test_settings(host="127.0.0.1", port=8000)

        app = FastAPI()
        add_static_file_routes(app.add_api_route, settings, static_paths, create_api_routing_config())

        client = _create_test_client(app)
        response = client.get("/manifest.json")
        assert response.status_code == 404
        assert "Manifest not found" in response.text

    def test_spa_middleware_serves_existing_static_file_directly(self, tmp_path: Path) -> None:
        """A GET for a path that resolves to an existing file under dist_dir is served as that
        file (not the SPA index fallback), with the same security headers applied."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_spa_middleware
        from filomesa.presentation.config_factory import create_api_routing_config

        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()
        assets_dir = dist_dir / "assets"
        assets_dir.mkdir()

        asset_content = "console.log('hello');"
        (assets_dir / "app.js").write_text(asset_content, encoding="utf-8")

        index_content = "<html>index</html>"
        index_path = dist_dir / "index.html"
        index_path.write_text(index_content, encoding="utf-8")

        static_paths = StaticFilePaths(
            dist_dir=dist_dir,
            index_html=index_path,
            manifest_json=dist_dir / "manifest.json",
        )

        settings = make_test_settings(host="127.0.0.1", port=8000)

        app = FastAPI()
        add_spa_middleware(app, settings, static_paths, create_api_routing_config())

        client = _create_test_client(app)
        response = client.get("/assets/app.js")

        assert response.status_code == 200
        assert response.text == asset_content
        # Confirms the direct-file branch was taken, not the index.html SPA fallback
        assert index_content not in response.text

        headers = response.headers
        assert headers["X-Content-Type-Options"] == "nosniff"
        assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "frame-ancestors" in headers["Content-Security-Policy"]

    def test_spa_middleware_with_no_dist_dir(self, tmp_path: Path) -> None:
        """Test that SPA middleware doesn't break when dist dir doesn't exist."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_spa_middleware
        from filomesa.presentation.config_factory import create_api_routing_config

        static_paths = StaticFilePaths(
            dist_dir=tmp_path / "nonexistent",
            index_html=tmp_path / "nonexistent" / "index.html",
            manifest_json=tmp_path / "nonexistent" / "manifest.json",
        )

        settings = make_test_settings(host="127.0.0.1", port=8000)

        app = FastAPI()

        @app.get("/test")
        async def route_under_test():  # pyright: ignore[reportUnusedFunction]  # Registered as FastAPI route
            return {"message": "test"}

        add_spa_middleware(app, settings, static_paths, create_api_routing_config())

        client = _create_test_client(app)
        response = client.get("/test")
        # Should still work since dist doesn't exist, middleware does nothing
        assert response.status_code == 200

    def test_static_file_routes_with_no_dist_dir(self, tmp_path: Path) -> None:
        """Test that static file routes don't break when dist dir doesn't exist."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_static_file_routes
        from filomesa.presentation.config_factory import create_api_routing_config

        static_paths = StaticFilePaths(
            dist_dir=tmp_path / "nonexistent",
            index_html=tmp_path / "nonexistent" / "index.html",
            manifest_json=tmp_path / "nonexistent" / "manifest.json",
        )

        settings = make_test_settings(host="127.0.0.1", port=8000)

        app = FastAPI()
        # Should not raise an error even if dist doesn't exist
        add_static_file_routes(app.add_api_route, settings, static_paths, create_api_routing_config())

        # App should be created without errors
        assert app is not None

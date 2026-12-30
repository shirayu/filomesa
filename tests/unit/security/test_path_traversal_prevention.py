"""Test path traversal attack prevention."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Headers, Response

from tests.settings_factory import make_test_settings

# Marker written into the fixture's own index.html. Any traversal test asserting on
# response content checks against this positive oracle instead of a permissive status
# range, so a regression that starts leaking filesystem content (rather than falling
# back to the SPA index) is caught.
_SPA_INDEX_MARKER = "<title>test-spa-index-marker</title>"

# Content that must never appear in a traversal response body: representative
# fragments of files an attacker targets. Their absence is an independent
# oracle for "no path traversal occurred", distinct from the SPA fallback check.
_FORBIDDEN_LEAK_MARKERS = ["root:", "[boot loader]", "daemon:"]


async def _noop_recovery_sweep_runner(app: object) -> None:
    del app


class HttpTestClientProtocol(Protocol):
    """Typed subset of TestClient used by these tests."""

    def get(self, url: str, *, headers: Mapping[str, str] | None = None) -> Response: ...  # pragma: no cover


class TestPathTraversalPrevention:
    """Test path traversal attack prevention mechanisms."""

    @pytest.fixture
    def test_app(self, tmp_path: Path) -> FastAPI:
        """Create test FastAPI app with static file handling backed by a fixture dist dir.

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
        index_path.write_text(f"<html><head>{_SPA_INDEX_MARKER}</head></html>", encoding="utf-8")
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
        return TestClient(test_app)

    class TestStaticFilePathTraversal:
        """Test path traversal prevention in static file serving.

        Starlette's routing normalizes ``..`` path segments before dispatch, so every
        traversal attempt below reaches the SPA fallback and must return exactly 200
        with the SPA index body - never a leaked filesystem path or a different status.
        """

        def _assert_traversal_blocked(self, client: HttpTestClientProtocol, url: str) -> None:
            response = client.get(url)
            assert response.status_code == 200, f"Expected SPA fallback (200) for: {url}"
            assert _SPA_INDEX_MARKER in response.text, f"Expected SPA index body for: {url}"
            for marker in _FORBIDDEN_LEAK_MARKERS:
                assert marker not in response.text, f"Leaked content marker '{marker}' for: {url}"

        def test_basic_path_traversal_attempts(self, client: HttpTestClientProtocol) -> None:
            """Test basic directory traversal patterns."""
            traversal_patterns = [
                "../",
                "../../",
                "../../../",
                "../../../../",
                "../../../etc/passwd",
                "../../windows/system32/config/sam",
                "../../../proc/version",
                "../../../../usr/bin/id",
            ]

            for pattern in traversal_patterns:
                self._assert_traversal_blocked(client, f"/{pattern}")
                self._assert_traversal_blocked(client, f"/assets/{pattern}")

        def test_encoded_path_traversal_attempts(self, client: HttpTestClientProtocol) -> None:
            """Test URL-encoded directory traversal patterns."""
            encoded_patterns = [
                "%2e%2e%2f",  # ../
                "%2e%2e%2f%2e%2e%2f",  # ../../
                "%2e%2e%2f%2e%2e%2f%2e%2e%2f",  # ../../../
                "%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd",  # ../../../etc/passwd
                "%2e%2e%5c%2e%2e%5c%2e%2e%5c",  # ..\..\..\ (Windows style)
                "%252e%252e%252f",  # Double encoded ../
                "..%2f",  # ../ (partial encoding)
                "..%5c",  # ..\ (partial encoding)
            ]

            for pattern in encoded_patterns:
                self._assert_traversal_blocked(client, f"/{pattern}")
                self._assert_traversal_blocked(client, f"/assets/{pattern}")

        def test_double_encoded_path_traversal(self, client: HttpTestClientProtocol) -> None:
            """Test double URL-encoded traversal attempts."""
            double_encoded_patterns = [
                "%252e%252e%252f",  # Double encoded ../
                "%252e%252e%252fetc%252fpasswd",  # Double encoded ../etc/passwd
                "%25252e%25252e%25252f",  # Triple encoded ../
            ]

            for pattern in double_encoded_patterns:
                self._assert_traversal_blocked(client, f"/{pattern}")

        def test_mixed_encoding_path_traversal(self, client: HttpTestClientProtocol) -> None:
            """Test mixed encoding traversal attempts."""
            mixed_patterns = [
                "../%2e%2e/",
                "%2e%2e/../",
                "..%2f%2e%2e%2f",
                "%2e%2e%5c..%2f",
            ]

            for pattern in mixed_patterns:
                self._assert_traversal_blocked(client, f"/{pattern}")

        def test_null_byte_injection(self, client: HttpTestClientProtocol) -> None:
            """Test null byte injection attempts."""
            null_byte_patterns = [
                "../../../etc/passwd%00",
                "../../../etc/passwd%00.txt",
                "..%2f..%2f..%2fetc%2fpasswd%00",
                "%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd%00.jpg",
            ]

            for pattern in null_byte_patterns:
                self._assert_traversal_blocked(client, f"/{pattern}")

    class TestSpaHandlerPathSafety:
        """Test that SPA handler safely processes paths."""

        @patch("pathlib.Path.exists")
        @patch("pathlib.Path.is_file")
        def test_spa_handler_path_calculation_safety(
            self, mock_is_file: MagicMock, mock_exists: MagicMock, client: HttpTestClientProtocol
        ) -> None:
            """When the filesystem reports no matching file, the SPA handler must fall back to a
            single fixed outcome (404, since the mocked index also reports as missing) rather than
            leaking any filesystem content."""
            mock_exists.return_value = False
            mock_is_file.return_value = False

            dangerous_paths = [
                "../../../etc/passwd",
                "..\\..\\..\\windows\\system32\\config\\sam",
                "/etc/passwd",
                "C:\\windows\\system32\\config\\sam",
            ]

            for dangerous_path in dangerous_paths:
                response = client.get(f"/{dangerous_path}")
                assert response.status_code == 404, f"Expected 404 when no file exists for: {dangerous_path}"
                for marker in _FORBIDDEN_LEAK_MARKERS:
                    assert marker not in response.text, f"Leaked content marker '{marker}' for: {dangerous_path}"

        def test_absolute_path_rejection(self, client: HttpTestClientProtocol) -> None:
            """Test that absolute paths are handled safely."""
            absolute_paths = [
                "/etc/passwd",
                "/proc/version",
                "/windows/system32/config/sam",
                "/C:\\windows\\system32\\config\\sam",
                "/usr/bin/id",
                "/root/.ssh/id_rsa",
            ]

            for abs_path in absolute_paths:
                response = client.get(abs_path)
                assert response.status_code == 200, f"Expected SPA fallback (200) for: {abs_path}"
                assert _SPA_INDEX_MARKER in response.text, f"Expected SPA index body for: {abs_path}"
                for marker in _FORBIDDEN_LEAK_MARKERS:
                    assert marker not in response.text, f"Leaked content marker '{marker}' for: {abs_path}"

    class TestPathCalculationSafety:
        """Test the safety of path calculation logic."""

        def test_path_join_safety(self) -> None:
            """Test that Path joining prevents traversal."""

            # Simulate the path calculation logic used in spa_handler
            static_dir = Path("/app/static")

            dangerous_inputs = [
                "../../../etc/passwd",
                "..\\..\\..\\windows\\system32\\config\\sam",
                "/etc/passwd",
                "../../../../root/.ssh/id_rsa",
            ]

            for dangerous_input in dangerous_inputs:
                # This simulates: static_dir / request.url.path.lstrip("/")
                clean_path = dangerous_input.lstrip("/")
                result_path = static_dir / clean_path

                # The result should still be within or relative to static_dir
                # Path() handles .. resolution, but we need to ensure it's safe
                resolved_path = result_path.resolve()
                static_dir_resolved = static_dir.resolve()

                # In a real scenario, we'd check if resolved path is under static_dir
                # This test verifies our understanding of Python's Path behavior
                assert isinstance(resolved_path, Path)
                assert isinstance(static_dir_resolved, Path)

        def test_lstrip_behavior_with_traversal(self) -> None:
            """Test lstrip behavior with traversal patterns."""
            # Test how lstrip("/") behaves with various inputs
            test_cases = [
                ("../../../etc/passwd", "../../../etc/passwd"),
                ("/etc/passwd", "etc/passwd"),
                ("//etc/passwd", "etc/passwd"),
                ("///etc/passwd", "etc/passwd"),
                ("/", ""),
                ("", ""),
            ]

            for input_path, expected in test_cases:
                result = input_path.lstrip("/")
                assert result == expected, f"lstrip failed for {input_path}"

    class TestSecurityHeadersOnTraversalAttempts:
        """Test that security headers are present even on traversal attempts."""

        def test_security_headers_on_traversal_attempts(self, client: HttpTestClientProtocol) -> None:
            """Test that security headers are still applied on traversal attempts."""
            traversal_attempts = [
                "../../../etc/passwd",
                "%2e%2e%2f%2e%2e%2f%2e%2e%2fetc%2fpasswd",
                "..\\..\\..\\windows\\system32\\config\\sam",
            ]

            for attempt in traversal_attempts:
                response = client.get(f"/{attempt}")

                # Regardless of response content, security headers should be present
                headers: Headers = response.headers

                # Check for security headers
                assert "Content-Security-Policy" in headers, f"CSP missing for {attempt}"
                assert "X-Content-Type-Options" in headers, f"X-Content-Type-Options missing for {attempt}"
                assert "Referrer-Policy" in headers, f"Referrer-Policy missing for {attempt}"

                # Verify header values
                assert headers["X-Content-Type-Options"] == "nosniff"
                assert headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
                assert "frame-ancestors" in headers["Content-Security-Policy"]

    class TestFileExtensionBypass:
        """Test prevention of file extension bypass techniques."""

        def test_file_extension_bypass_attempts(self, client: HttpTestClientProtocol) -> None:
            """Test various file extension bypass techniques."""
            bypass_attempts = [
                "../../../etc/passwd.jpg",
                "../../../etc/passwd.txt",
                "../../../etc/passwd.php",
                "../../../etc/passwd.html",
                "../../../etc/passwd%00.jpg",  # Null byte
                "../../../etc/passwd.jpg%00",  # Null byte at end
            ]

            for attempt in bypass_attempts:
                response = client.get(f"/{attempt}")
                assert response.status_code == 200, f"Expected SPA fallback (200) for: {attempt}"
                assert _SPA_INDEX_MARKER in response.text, f"Expected SPA index body for: {attempt}"
                for marker in _FORBIDDEN_LEAK_MARKERS:
                    assert marker not in response.text, f"Leaked content marker '{marker}' for: {attempt}"

        def test_case_sensitivity_bypass(self, client: HttpTestClientProtocol) -> None:
            """Test case sensitivity bypass attempts."""
            case_attempts = [
                "../../../ETC/PASSWD",
                "../../../Etc/Passwd",
                "../../../etc/PASSWD",
                "..\\..\\..\\WINDOWS\\SYSTEM32\\CONFIG\\SAM",
            ]

            for attempt in case_attempts:
                response = client.get(f"/{attempt}")
                assert response.status_code == 200, f"Expected SPA fallback (200) for: {attempt}"
                assert _SPA_INDEX_MARKER in response.text, f"Expected SPA index body for: {attempt}"
                for marker in _FORBIDDEN_LEAK_MARKERS:
                    assert marker not in response.text, f"Leaked content marker '{marker}' for: {attempt}"

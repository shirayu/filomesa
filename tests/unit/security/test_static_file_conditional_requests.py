"""Regression tests for conditional GET (If-None-Match / If-Modified-Since) handling on static files."""

from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from starlette.middleware.gzip import GZipMiddleware

from filomesa.infrastructure.config.routing_config import APIRoutingConfig
from tests.settings_factory import make_test_settings


class HttpTestClientProtocol(Protocol):
    """Typed subset of TestClient used by these tests."""

    def get(self, url: str, *, headers: Mapping[str, str] | None = None) -> Response: ...  # pragma: no cover


def _create_test_client(app: FastAPI) -> HttpTestClientProtocol:
    return TestClient(app)


class TestStaticFileConditionalRequests:
    """Regression tests for conditional GET (If-None-Match / If-Modified-Since) handling."""

    @pytest.fixture
    def static_app(self, tmp_path: Path) -> tuple[FastAPI, APIRoutingConfig]:
        """Build a FastAPI app with both static routes and SPA middleware wired to a temp dist dir."""
        from fastapi import FastAPI

        from filomesa.infrastructure.config.app_config import StaticFilePaths
        from filomesa.infrastructure.server.static_files import add_spa_middleware, add_static_file_routes
        from filomesa.presentation.config_factory import create_api_routing_config

        dist_dir = tmp_path / "dist"
        dist_dir.mkdir()
        assets_dir = dist_dir / "assets"
        assets_dir.mkdir()

        manifest_path = dist_dir / "manifest.json"
        manifest_path.write_text('{"name": "test"}', encoding="utf-8")
        index_path = dist_dir / "index.html"
        index_path.write_text("<html>index</html>", encoding="utf-8")
        (assets_dir / "app.js").write_text("console.log('hello');", encoding="utf-8")
        (assets_dir / "app-a1b2c3d4.js").write_text("console.log('hashed');", encoding="utf-8")
        (dist_dir / "setup.html").write_text("<html>setup</html>", encoding="utf-8")
        (dist_dir / "large.txt").write_text("x" * 1200, encoding="utf-8")

        static_paths = StaticFilePaths(
            dist_dir=dist_dir,
            index_html=index_path,
            manifest_json=manifest_path,
        )

        settings = make_test_settings(host="127.0.0.1", port=8000)
        api_routing_config = create_api_routing_config()

        app = FastAPI()
        add_static_file_routes(app.add_api_route, settings, static_paths, api_routing_config)
        add_spa_middleware(app, settings, static_paths, api_routing_config)
        app.add_middleware(GZipMiddleware, minimum_size=1000)

        return app, api_routing_config

    def _get_validators(self, client: HttpTestClientProtocol, url: str) -> tuple[str, str]:
        response = client.get(url)
        assert response.status_code == 200
        etag = response.headers["etag"]
        last_modified = response.headers["last-modified"]
        return etag, last_modified

    def test_matching_if_none_match_returns_304_for_static_route(
        self, static_app: tuple[FastAPI, APIRoutingConfig]
    ) -> None:
        """A static route request with a matching If-None-Match must return 304 with an empty body."""
        app, api_routing_config = static_app
        client = _create_test_client(app)
        etag, _ = self._get_validators(client, api_routing_config.manifest_endpoint)

        response = client.get(api_routing_config.manifest_endpoint, headers={"If-None-Match": etag})

        assert response.status_code == 304
        assert response.text == ""
        assert response.headers.get("etag") == etag

    @pytest.mark.parametrize(
        ("url", "expected_cache_control"),
        [
            ("/", "no-cache"),
            ("/setup.html", "no-cache"),
            ("/assets/app-a1b2c3d4.js", "public, max-age=31536000, immutable"),
            ("/manifest.json", "public, max-age=86400"),
        ],
    )
    def test_cache_control_policy_is_applied_to_200_and_304(
        self,
        static_app: tuple[FastAPI, APIRoutingConfig],
        url: str,
        expected_cache_control: str,
    ) -> None:
        app, _ = static_app
        client = _create_test_client(app)

        response = client.get(url)
        assert response.status_code == 200
        assert response.headers["cache-control"] == expected_cache_control

        not_modified = client.get(url, headers={"If-None-Match": response.headers["etag"]})
        assert not_modified.status_code == 304
        assert not_modified.headers["cache-control"] == expected_cache_control

    def test_gzip_static_response_keeps_vary_header(self, static_app: tuple[FastAPI, APIRoutingConfig]) -> None:
        app, _ = static_app
        client = _create_test_client(app)

        response = client.get("/large.txt", headers={"Accept-Encoding": "gzip"})

        assert response.status_code == 200
        assert response.headers["content-encoding"] == "gzip"
        assert "Accept-Encoding" in response.headers["vary"]

    def test_matching_if_none_match_returns_304_for_spa_asset(
        self, static_app: tuple[FastAPI, APIRoutingConfig]
    ) -> None:
        """A direct-asset SPA fallback request with a matching If-None-Match must return 304."""
        app, _ = static_app
        client = _create_test_client(app)
        etag, _ = self._get_validators(client, "/assets/app.js")

        response = client.get("/assets/app.js", headers={"If-None-Match": etag})

        assert response.status_code == 304
        assert response.text == ""

    def test_matching_if_modified_since_returns_304_when_if_none_match_absent(
        self, static_app: tuple[FastAPI, APIRoutingConfig]
    ) -> None:
        """If-Modified-Since alone (no If-None-Match) with a matching date must return 304."""
        app, api_routing_config = static_app
        client = _create_test_client(app)
        _, last_modified = self._get_validators(client, api_routing_config.manifest_endpoint)

        response = client.get(
            api_routing_config.manifest_endpoint,
            headers={"If-Modified-Since": last_modified},
        )

        assert response.status_code == 304
        assert response.text == ""

    def test_non_matching_if_none_match_returns_200_with_body(
        self, static_app: tuple[FastAPI, APIRoutingConfig]
    ) -> None:
        """A non-matching If-None-Match must fall through to a normal 200 response with the body."""
        app, api_routing_config = static_app
        client = _create_test_client(app)

        response = client.get(
            api_routing_config.manifest_endpoint,
            headers={"If-None-Match": '"does-not-match"'},
        )

        assert response.status_code == 200
        assert response.text == '{"name": "test"}'

    def test_if_none_match_takes_precedence_over_if_modified_since(
        self, static_app: tuple[FastAPI, APIRoutingConfig]
    ) -> None:
        """RFC 7232 section 3.3: when If-None-Match is present, If-Modified-Since must be ignored.

        A non-matching If-None-Match combined with a matching If-Modified-Since must still return 200.
        """
        app, api_routing_config = static_app
        client = _create_test_client(app)
        _, last_modified = self._get_validators(client, api_routing_config.manifest_endpoint)

        response = client.get(
            api_routing_config.manifest_endpoint,
            headers={
                "If-None-Match": '"does-not-match"',
                "If-Modified-Since": last_modified,
            },
        )

        assert response.status_code == 200
        assert response.text == '{"name": "test"}'

    def test_304_response_preserves_security_headers(self, static_app: tuple[FastAPI, APIRoutingConfig]) -> None:
        """A 304 response must still carry the essential security headers."""
        app, api_routing_config = static_app
        client = _create_test_client(app)
        etag, _ = self._get_validators(client, api_routing_config.manifest_endpoint)

        response = client.get(api_routing_config.manifest_endpoint, headers={"If-None-Match": etag})

        assert response.status_code == 304
        assert response.headers["X-Content-Type-Options"] == "nosniff"
        assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert "frame-ancestors" in response.headers["Content-Security-Policy"]

    def test_wildcard_if_none_match_returns_304(self, static_app: tuple[FastAPI, APIRoutingConfig]) -> None:
        """An If-None-Match: * must match any existing representation and return 304."""
        app, api_routing_config = static_app
        client = _create_test_client(app)

        response = client.get(api_routing_config.manifest_endpoint, headers={"If-None-Match": "*"})

        assert response.status_code == 304
        assert response.text == ""

    def test_weak_validator_in_if_none_match_never_matches(self, static_app: tuple[FastAPI, APIRoutingConfig]) -> None:
        """RFC 7232 section 2.3.2: a weak validator (W/-prefixed) never satisfies a strong comparison,
        even when it is followed by a strong validator that does match."""
        app, api_routing_config = static_app
        client = _create_test_client(app)
        etag, _ = self._get_validators(client, api_routing_config.manifest_endpoint)

        response = client.get(
            api_routing_config.manifest_endpoint,
            headers={"If-None-Match": f'W/"weak-does-not-match", {etag}'},
        )

        assert response.status_code == 304
        assert response.text == ""

    def test_only_weak_validator_in_if_none_match_falls_through_to_200(
        self, static_app: tuple[FastAPI, APIRoutingConfig]
    ) -> None:
        """A weak-only If-None-Match list must never satisfy the strong comparison, so the request
        falls through to a normal 200 response."""
        app, api_routing_config = static_app
        client = _create_test_client(app)

        response = client.get(
            api_routing_config.manifest_endpoint,
            headers={"If-None-Match": 'W/"weak-does-not-match"'},
        )

        assert response.status_code == 200
        assert response.text == '{"name": "test"}'

    def test_unparsable_if_modified_since_falls_through_to_200(
        self, static_app: tuple[FastAPI, APIRoutingConfig]
    ) -> None:
        """An If-Modified-Since header that cannot be parsed as a date must not raise and must fall
        through to a normal 200 response."""
        app, api_routing_config = static_app
        client = _create_test_client(app)

        response = client.get(
            api_routing_config.manifest_endpoint,
            headers={"If-Modified-Since": "not-a-valid-http-date"},
        )

        assert response.status_code == 200
        assert response.text == '{"name": "test"}'

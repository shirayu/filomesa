"""HSTS follows its own opt-in setting on static file responses."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.settings_factory import make_test_settings


def _static_client(tmp_path: Path, *, hsts_enabled: bool) -> tuple[TestClient, tuple[str, ...]]:
    from filomesa.infrastructure.config.app_config import StaticFilePaths
    from filomesa.infrastructure.server.static_files import add_spa_middleware, add_static_file_routes
    from filomesa.presentation.config_factory import create_api_routing_config

    dist_dir = tmp_path / "dist"
    dist_dir.mkdir()
    index_path = dist_dir / "index.html"
    index_path.write_text("<html>index</html>", encoding="utf-8")
    (dist_dir / "robots.txt").write_text("User-agent: *", encoding="utf-8")
    static_paths = StaticFilePaths(dist_dir=dist_dir, index_html=index_path, manifest_json=dist_dir / "m.json")

    # make_test_settings keeps cookie_secure=True, so HSTS must follow its own setting only.
    settings = make_test_settings(hsts_enabled=hsts_enabled)
    assert settings.auth.cookie_secure is True
    app = FastAPI()
    routing_config = create_api_routing_config()
    add_static_file_routes(app.add_api_route, settings, static_paths, routing_config)
    add_spa_middleware(app, settings, static_paths, routing_config)
    return TestClient(app), ("/", routing_config.robots_endpoint)


def test_static_file_responses_omit_hsts_by_default_even_with_secure_cookies(tmp_path: Path) -> None:
    """HSTS is an explicit opt-in, while the other hardening headers stay unconditional."""
    client, paths = _static_client(tmp_path, hsts_enabled=False)
    for path in paths:
        response = client.get(path)

        assert response.status_code == 200
        assert "Strict-Transport-Security" not in response.headers
        assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
        assert "camera=()" in response.headers["Permissions-Policy"]


def test_static_file_responses_send_hsts_when_enabled(tmp_path: Path) -> None:
    """The opt-in sends the fixed one-year value without includeSubDomains or preload."""
    client, paths = _static_client(tmp_path, hsts_enabled=True)
    for path in paths:
        response = client.get(path)

        assert response.status_code == 200
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"

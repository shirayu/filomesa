"""Tests for check_vite_proxy script."""

from pathlib import Path

import pytest

from scripts.lint.py.repo.check_vite_proxy import (
    _extract_api_prefix_values,
    _extract_routing_config_literals,
    _extract_vite_proxy_keys,
    main,
)


def _write(tmp_path: Path, name: str, content: str) -> Path:
    p = tmp_path / name
    p.write_text(content, encoding="utf-8")
    return p


class TestExtractViteProxyKeys:
    def test_extracts_all_proxy_keys(self, tmp_path: Path) -> None:
        vite = _write(
            tmp_path,
            "vite.config.ts",
            """
    server: {
      proxy: {
        "/api": { target: "http://localhost:25071", changeOrigin: true },
        "/auth": { target: "http://localhost:25071", changeOrigin: true },
        "/health": { target: "http://localhost:25071", changeOrigin: true },
      },
    },
""",
        )
        assert _extract_vite_proxy_keys(vite) == {"/api", "/auth", "/health"}

    def test_returns_empty_when_no_proxy_block(self, tmp_path: Path) -> None:
        vite = _write(tmp_path, "vite.config.ts", "export default defineConfig({});")
        assert _extract_vite_proxy_keys(vite) == set()


class TestExtractApiPrefixValues:
    def test_extracts_api_prefix_enum(self, tmp_path: Path) -> None:
        constants = _write(
            tmp_path,
            "constants.py",
            '''
class APIPrefix(StrEnum):
    """API path prefixes for routing."""

    AUTH = "/auth"
    API = "/api"
    V1 = "/v1"


class APIEndpoint(StrEnum):
    FAVICON = "/favicon.ico"
''',
        )
        result = _extract_api_prefix_values(constants)
        assert set(result) == {"/auth", "/api", "/v1"}

    def test_exits_when_class_not_found(self, tmp_path: Path) -> None:
        constants = _write(tmp_path, "constants.py", "# no APIPrefix here")
        with pytest.raises(SystemExit):
            _extract_api_prefix_values(constants)


class TestExtractRoutingConfigLiterals:
    def test_extracts_literal_prefixes(self, tmp_path: Path) -> None:
        routing = _write(
            tmp_path,
            "routing_config.py",
            """
    @property
    def api_prefixes(self) -> tuple[str, ...]:
        return (self.auth_prefix, self.api_prefix, self.v1_prefix, "/health")
""",
        )
        assert _extract_routing_config_literals(routing) == ["/health"]

    def test_returns_empty_when_no_literals(self, tmp_path: Path) -> None:
        routing = _write(
            tmp_path,
            "routing_config.py",
            """
    @property
    def api_prefixes(self) -> tuple[str, ...]:
        return (self.auth_prefix, self.api_prefix, self.v1_prefix)
""",
        )
        assert _extract_routing_config_literals(routing) == []


class TestMain:
    def _make_repo(self, tmp_path: Path, proxy_keys: list[str]) -> None:
        proxy_entries = "\n".join(
            f'        "{k}": {{ target: "http://localhost:25071", changeOrigin: true }},' for k in proxy_keys
        )
        _write(
            tmp_path,
            "vite.config.ts",
            f"""
    server: {{
      proxy: {{
{proxy_entries}
      }},
    }},
""",
        )
        presentation_dir = tmp_path / "filomesa" / "presentation"
        presentation_dir.mkdir(parents=True)
        (presentation_dir / "constants.py").write_text(
            """
class APIPrefix(StrEnum):
    AUTH = "/auth"
    API = "/api"
    V1 = "/v1"

class Other(StrEnum):
    pass
""",
            encoding="utf-8",
        )
        config_dir = tmp_path / "filomesa" / "infrastructure" / "config"
        config_dir.mkdir(parents=True)
        (config_dir / "routing_config.py").write_text(
            """
    @property
    def api_prefixes(self) -> tuple[str, ...]:
        return (self.auth_prefix, self.api_prefix, self.v1_prefix, "/health")
""",
            encoding="utf-8",
        )

    def test_passes_when_all_prefixes_covered(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        self._make_repo(tmp_path, ["/auth", "/api", "/v1", "/health"])
        import scripts.lint.py.repo.check_vite_proxy as mod

        monkeypatch.setattr(mod, "__file__", str(tmp_path / "scripts" / "lint" / "py" / "repo" / "check_vite_proxy.py"))
        (tmp_path / "scripts").mkdir(exist_ok=True)
        assert main() == 0

    def test_fails_when_prefix_missing(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.chdir(tmp_path)
        self._make_repo(tmp_path, ["/auth", "/api", "/v1"])  # /health missing
        import scripts.lint.py.repo.check_vite_proxy as mod

        monkeypatch.setattr(mod, "__file__", str(tmp_path / "scripts" / "lint" / "py" / "repo" / "check_vite_proxy.py"))
        (tmp_path / "scripts").mkdir(exist_ok=True)
        assert main() == 1

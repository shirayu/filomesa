import json
import re
import sys
from pathlib import Path

import pytest

from scripts.lint.py.repo.check_url_domains import (
    check_domain,
    check_line_domains,
    load_config,
    main,
    normalize_matched_domain,
    should_check_file,
)

# regex: justified - fixture mirrors the production URL-domain extraction pattern under test
URL_PATTERN = re.compile(r"https?://([a-zA-Z0-9.\-_]+)")
# regex: justified - fixture mirrors the production email-domain extraction pattern under test
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9.\-_+]+@([a-zA-Z0-9.\-_]+\.[a-zA-Z]{2,})")


def _config() -> dict[str, object]:
    return {
        "allowed_external_domains": ["api.example.org"],
        "allowed_domains": ["example.com"],
        "allowed_tlds": ["test"],
        "blocked_domains": ["blocked.com"],
        "blocked_tlds": ["invalid"],
    }


def test_committed_url_domains_config_smoke() -> None:
    config = load_config(Path("config/policy/url-domains.json"))

    assert config["schema_version"] == 1
    assert check_domain("example.com", config) == (True, None)
    assert check_domain("docs.example.com", config) == (True, None)
    assert check_domain("localhost", config) == (True, None)
    assert check_domain("127.0.0.1", config) == (True, None)
    assert check_domain("api.openai.com", config) == (True, None)
    assert check_domain("github.com", config) == (True, None)

    is_allowed, reason = check_domain("test.com", config)
    assert is_allowed is False
    assert reason is not None
    assert "blocked domain 'test.com'" in reason

    is_allowed, reason = check_domain("service.local", config)
    assert is_allowed is False
    assert reason is not None
    assert "blocked TLD '.local'" in reason

    is_allowed, reason = check_domain("unregistered-domain.dev", config)
    assert is_allowed is False
    assert reason is not None
    assert "not recognized" in reason


def test_should_check_markdown_under_configured_documentation_root(tmp_path: Path) -> None:
    documentation_root = tmp_path / "project-docs"
    path = documentation_root / "cross-cutting" / "url-domains.md"
    path.parent.mkdir(parents=True)
    path.write_text("# URL domains", encoding="utf-8")

    assert should_check_file(path, tmp_path, (documentation_root,))


def test_should_not_check_unconfigured_markdown_directory(tmp_path: Path) -> None:
    documentation_root = tmp_path / "project-docs"
    path = tmp_path / "other-docs" / "legacy.md"
    path.parent.mkdir(parents=True)
    path.write_text("# Legacy", encoding="utf-8")

    assert not should_check_file(path, tmp_path, (documentation_root,))


def test_should_check_root_readme(tmp_path: Path) -> None:
    path = tmp_path / "README.md"
    path.write_text("# Project", encoding="utf-8")

    assert should_check_file(path, tmp_path)


def test_check_line_domains_ignores_url_allow_line() -> None:
    issues = check_line_domains(
        "Allowed exception: https://unknown.example lint: url-allow",
        _config(),
        URL_PATTERN,
        EMAIL_PATTERN,
    )

    assert issues == []


def test_check_line_domains_reports_url_and_email_domains() -> None:
    blocked_domain = "blocked" + ".com"
    unknown_domain = "unknown" + ".dev"
    issues = check_line_domains(
        f"See https://{blocked_domain}/path and mail admin@{unknown_domain}.",
        _config(),
        URL_PATTERN,
        EMAIL_PATTERN,
    )

    assert issues == [
        f"Domain '{blocked_domain}' is blocked by configuration (matches blocked domain '{blocked_domain}').",
        f"Domain '{unknown_domain}' is not recognized. Please add it to 'url-domains.json' or use a compliant domain.",
    ]


def test_normalize_matched_domain_strips_port_and_trailing_punctuation() -> None:
    assert normalize_matched_domain("example.com:8443") == "example.com"
    assert normalize_matched_domain("example.com),") == "example.com"


def test_check_domain_reports_blocked_tld_and_unknown_domain() -> None:
    assert check_domain("service.invalid", _config()) == (
        False,
        "Domain 'service.invalid' is blocked by configuration (uses blocked TLD '.invalid').",
    )
    assert check_domain("service.dev", _config()) == (
        False,
        "Domain 'service.dev' is not recognized. Please add it to 'url-domains.json' or use a compliant domain.",
    )


@pytest.mark.parametrize(
    "relative_path",
    [
        ".env",
        ".env.local",
        "package.json",
        "README.md",
        "docs/guide.md",
    ],
)
def test_should_check_target_file_kinds(tmp_path: Path, relative_path: str) -> None:
    path = tmp_path / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")

    assert should_check_file(path, tmp_path, (tmp_path / "docs",))


@pytest.mark.parametrize(
    "relative_path",
    [
        "coverage/report.md",
        "node_modules/pkg/package.json",
        ".venv/README.md",
        ".venv-container/README.md",
        "tmp/README.md",
    ],
)
def test_should_not_check_excluded_directories(tmp_path: Path, relative_path: str) -> None:
    path = tmp_path / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")

    assert not should_check_file(path, tmp_path, (tmp_path / "docs",))


def test_main_reports_forbidden_domain_in_checked_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    blocked_domain = "blocked" + ".com"
    config_path = tmp_path / "url-domains.json"
    config_path.write_text(json.dumps(_config()), encoding="utf-8")
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "README.md").write_text(f"See https://{blocked_domain}/docs.\n", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "check_url_domains.py",
            "--config",
            str(config_path),
            "--root",
            str(tmp_path),
            "--documentation-root",
            str(docs),
        ],
    )

    assert main() == 1
    captured = capsys.readouterr()
    assert "docs/README.md:1" in captured.err
    assert f"blocked domain '{blocked_domain}'" in captured.err

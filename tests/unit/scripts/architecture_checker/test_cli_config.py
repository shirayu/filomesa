"""Tests for architecture checker CLI configuration loading."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

import scripts.packages.architecture_checker.cli_config as cli_config
from scripts.packages.architecture_checker.cli_config import (
    load_aggregate_config,
    load_raise_config,
    validate_backend_directory,
)


def _logger() -> logging.Logger:
    return logging.getLogger("test")


def test_validate_backend_directory_missing(tmp_path: Path) -> None:
    missing = tmp_path / "backend"
    with pytest.raises(SystemExit):
        validate_backend_directory(missing, _logger())


def test_validate_backend_directory_not_dir(tmp_path: Path) -> None:
    file_path = tmp_path / "backend.txt"
    file_path.write_text("nope")
    with pytest.raises(SystemExit):
        validate_backend_directory(file_path, _logger())


def test_load_aggregate_config_success(tmp_path: Path) -> None:
    config_path = tmp_path / "aggregates.json"
    config_path.write_text(json.dumps({"aggregates": {"Root": ["Child"]}}))

    config = load_aggregate_config(config_path, _logger())

    assert config is not None
    assert config.aggregates["Root"] == ["Child"]


def test_load_aggregate_config_missing_file(tmp_path: Path) -> None:
    config_path = tmp_path / "missing.json"
    with pytest.raises(SystemExit):
        load_aggregate_config(config_path, _logger())


def test_load_aggregate_config_invalid_json(tmp_path: Path) -> None:
    config_path = tmp_path / "broken.json"
    config_path.write_text("{not json")
    with pytest.raises(SystemExit):
        load_aggregate_config(config_path, _logger())


def test_load_aggregate_config_unexpected_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_path = tmp_path / "aggregates.json"
    config_path.write_text(json.dumps({"aggregates": {"Root": ["Child"]}}))

    def _boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("boom")

    monkeypatch.setattr(cli_config.json, "load", _boom)

    with pytest.raises(SystemExit):
        load_aggregate_config(config_path, _logger())


def test_load_raise_config_none_returns_none(tmp_path: Path) -> None:
    assert load_raise_config(None, _logger()) is None


def test_load_raise_config_explicit_path(tmp_path: Path) -> None:
    config_path = tmp_path / "raise.json"
    config_path.write_text(json.dumps({"rules": []}))

    config = load_raise_config(config_path, _logger())

    assert config is not None
    assert config.rules == []


def test_load_raise_config_committed_policy_smoke() -> None:
    config = load_raise_config(Path("config/backend/raise.json"), _logger())

    assert config is not None
    assert config.enforce_app_exception is True
    assert config.rules

    for rule in config.rules:
        assert rule.allowed_exceptions
        assert rule.locations
        assert rule.reason

    assert config.is_exception_allowed(
        "ValueError",
        Path("/repo/filomesa/infrastructure/config/settings.py"),
    ) == (
        True,
        "Configuration loaders surface ValueError when secrets or settings are invalid",
    )
    assert config.is_exception_allowed(
        "HTTPException",
        Path("/repo/filomesa/infrastructure/server/static_files.py"),
    ) == (
        True,
        "Static file adapter mirrors FastAPI HTTPException semantics",
    )


def test_load_raise_config_missing_file(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"

    with pytest.raises(SystemExit):
        load_raise_config(missing, _logger())


def test_load_raise_config_invalid_json(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{broken")

    with pytest.raises(SystemExit):
        load_raise_config(bad, _logger())


def test_load_raise_config_unexpected_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config_path = tmp_path / "raise.json"
    config_path.write_text(json.dumps({"rules": []}))

    def _boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("boom")

    monkeypatch.setattr(cli_config.json, "load", _boom)

    with pytest.raises(SystemExit):
        load_raise_config(config_path, _logger())

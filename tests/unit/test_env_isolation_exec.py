"""Unit tests for the pytest-launch env isolation wrapper's exec boundary."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from tests import env_isolation_exec


class _RecordingExecvp:
    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    def __call__(self, file: str, args: Sequence[str]) -> None:
        self.calls.append((file, list(args)))


def test_strips_blocked_app_config_before_exec(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FILOMESA_BOOTSTRAP_CONFIG_FILE", "/etc/filomesa/bootstrap.json")
    monkeypatch.setenv("FILOMESA_DATABASE_PROVISIONING_URL", "postgresql+asyncpg://filomesa:pw@db:5432/filomesa")

    recording_execvp = _RecordingExecvp()
    monkeypatch.setattr(env_isolation_exec.os, "execvp", recording_execvp)

    exit_code = env_isolation_exec.main(["--", "uv", "run", "pytest"])

    assert exit_code == 0
    assert recording_execvp.calls == [("uv", ["uv", "run", "pytest"])]
    assert "FILOMESA_BOOTSTRAP_CONFIG_FILE" not in env_isolation_exec.os.environ
    assert env_isolation_exec.os.environ["FILOMESA_DATABASE_PROVISIONING_URL"] == (
        "postgresql+asyncpg://filomesa:pw@db:5432/filomesa"
    )


def test_rejects_missing_command() -> None:
    exit_code = env_isolation_exec.main(["--"])

    assert exit_code == 2


def test_accepts_command_without_leading_separator(monkeypatch: pytest.MonkeyPatch) -> None:
    recording_execvp = _RecordingExecvp()
    monkeypatch.setattr(env_isolation_exec.os, "execvp", recording_execvp)

    exit_code = env_isolation_exec.main(["uv", "run", "pytest"])

    assert exit_code == 0
    assert recording_execvp.calls == [("uv", ["uv", "run", "pytest"])]


def test_seeds_storage_test_credentials_from_app_config_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FILOMESA_STORAGE_TEST_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY", raising=False)
    monkeypatch.setenv("FILOMESA_STORAGE__ACCESS_KEY_ID", "generated-access-key")
    monkeypatch.setenv("FILOMESA_STORAGE__SECRET_ACCESS_KEY", "generated-secret-key")

    recording_execvp = _RecordingExecvp()
    monkeypatch.setattr(env_isolation_exec.os, "execvp", recording_execvp)

    exit_code = env_isolation_exec.main(["--", "uv", "run", "pytest"])

    assert exit_code == 0
    assert env_isolation_exec.os.environ["FILOMESA_STORAGE_TEST_ACCESS_KEY_ID"] == "generated-access-key"
    assert env_isolation_exec.os.environ["FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY"] == "generated-secret-key"
    assert "FILOMESA_STORAGE__ACCESS_KEY_ID" not in env_isolation_exec.os.environ
    assert "FILOMESA_STORAGE__SECRET_ACCESS_KEY" not in env_isolation_exec.os.environ


def test_does_not_override_explicit_storage_test_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FILOMESA_STORAGE_TEST_ACCESS_KEY_ID", "explicit-access-key")
    monkeypatch.setenv("FILOMESA_STORAGE__ACCESS_KEY_ID", "generated-access-key")

    recording_execvp = _RecordingExecvp()
    monkeypatch.setattr(env_isolation_exec.os, "execvp", recording_execvp)

    exit_code = env_isolation_exec.main(["--", "uv", "run", "pytest"])

    assert exit_code == 0
    assert env_isolation_exec.os.environ["FILOMESA_STORAGE_TEST_ACCESS_KEY_ID"] == "explicit-access-key"

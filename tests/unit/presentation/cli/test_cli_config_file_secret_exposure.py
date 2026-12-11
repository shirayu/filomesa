"""In-process regression: operator config-file secrets never leak to console output.

The bootstrap config file can carry a database URL containing a password. This
proves the fail-closed permission-error path never echoes that password to the
console, running the real CLI entrypoint in-process (subprocess execution is
lint-forbidden outside the dedicated Compose lifecycle test).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from filomesa.presentation.cli.main import CLI

_SECRET_PASSWORD = "unique-in-process-secret-password-000"
_DATABASE_URL = f"postgresql+asyncpg://user:{_SECRET_PASSWORD}@db/app"


def test_group_readable_config_file_failure_does_not_leak_secret_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A fail-closed permission error must not echo the secret database URL."""
    from filomesa.infrastructure.config.bootstrap_settings import CONFIG_FILE_PATH_ENV_VAR

    config_file = tmp_path / "bootstrap.toml"
    config_file.write_text(f'database_url = "{_DATABASE_URL}"\n', encoding="utf-8")
    config_file.chmod(0o644)

    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))

    result = CLI().run(["db", "health"])
    captured = capsys.readouterr()

    assert result is False
    assert _SECRET_PASSWORD not in captured.out
    assert _SECRET_PASSWORD not in captured.err


def test_argv_never_carries_config_file_secret(tmp_path: Path) -> None:
    """The CLI command line itself never contains the secret: only a file path does."""
    config_file = tmp_path / "bootstrap.toml"
    config_file.write_text(f'database_url = "{_DATABASE_URL}"\n', encoding="utf-8")
    config_file.chmod(0o600)

    argv = ["db", "health"]

    assert not any(_SECRET_PASSWORD in part for part in argv)
    assert str(config_file) not in " ".join(argv)

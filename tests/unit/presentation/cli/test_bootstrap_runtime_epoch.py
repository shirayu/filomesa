"""Tests for the runtime write epoch recovery bootstrap command."""

from argparse import Namespace
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap import runtime_epoch_recovery as command_module
from filomesa.presentation.cli.bootstrap import runtime_epoch as cli_module
from filomesa.presentation.cli.bootstrap.runtime_epoch import BootstrapRuntimeEpochCommand

_URL_SECRET = "postgresql+asyncpg://user:url-password-secret@db:5432/filomesa"


def _args(tmp_path: Path) -> Namespace:
    url_file = tmp_path / "database-url"
    url_file.write_text(_URL_SECRET, encoding="utf-8", newline="")
    url_file.chmod(0o600)
    return Namespace(
        provisioning_database_url_file=url_file,
        runtime_bundle=tmp_path / "runtime-secrets",
        legacy_bundle=tmp_path / "legacy-secrets",
    )


def test_command_reports_failure_without_leaking_database_url(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    console = MagicMock()
    monkeypatch.setattr(cli_module, "rich_console", console)
    monkeypatch.setattr(command_module, "read_retained_active_epoch", AsyncMock(return_value=None))
    error = AppException(ServerErrorCode.CONFIGURATION_ERROR, message="no matching legacy token")
    monkeypatch.setattr(command_module, "recover_runtime_epoch_token", MagicMock(side_effect=error))

    assert BootstrapRuntimeEpochCommand().handle(_args(tmp_path)) is False

    console.print_error.assert_called_once_with("no matching legacy token", title="Runtime Epoch Recovery Failed")
    console.print_success.assert_not_called()


def test_command_succeeds_without_touching_state_for_a_fresh_database(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    console = MagicMock()
    monkeypatch.setattr(cli_module, "rich_console", console)
    monkeypatch.setattr(command_module, "read_retained_active_epoch", AsyncMock(return_value=None))

    assert BootstrapRuntimeEpochCommand().handle(_args(tmp_path)) is True

    console.print_success.assert_called_once_with(
        "No retained runtime write epoch; nothing to recover.", title="Runtime Epoch Recovery"
    )
    console.print_error.assert_not_called()
    assert not (tmp_path / "runtime-secrets").exists()

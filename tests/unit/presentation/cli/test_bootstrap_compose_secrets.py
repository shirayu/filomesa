"""Tests for the Compose deployment state bootstrap command."""

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli.bootstrap import compose_secrets as command_module
from filomesa.presentation.cli.bootstrap.compose_secrets import BootstrapComposeSecretsCommand


def test_bootstrap_compose_secrets_command_prepares_database_urls(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    console = MagicMock()
    prepare = MagicMock()
    monkeypatch.setattr(command_module, "materialize_compose_secrets", prepare)
    monkeypatch.setattr(command_module, "rich_console", console)
    args = Namespace(
        provisioning_bundle=tmp_path / "provisioning-secrets",
        runtime_bundle=tmp_path / "runtime-secrets",
        provisioning_database_root=tmp_path / "provisioning-database",
        runtime_database_root=tmp_path / "runtime-database",
    )

    assert BootstrapComposeSecretsCommand().handle(args) is True

    prepare.assert_called_once_with(
        args.provisioning_bundle,
        args.runtime_bundle,
        args.provisioning_database_root,
        args.runtime_database_root,
    )
    console.print_success.assert_called_once_with(
        "Compose deployment state is ready.", title="Bootstrap Compose Secrets"
    )


def test_bootstrap_compose_secrets_command_reports_bootstrap_errors(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    console = MagicMock()
    error = AppException(ServerErrorCode.CONFIGURATION_ERROR, message="invalid bundle")
    monkeypatch.setattr(command_module, "materialize_compose_secrets", MagicMock(side_effect=error))
    monkeypatch.setattr(command_module, "rich_console", console)
    args = Namespace(
        provisioning_bundle=tmp_path / "provisioning-secrets",
        runtime_bundle=tmp_path / "runtime-secrets",
        provisioning_database_root=tmp_path / "provisioning-database",
        runtime_database_root=tmp_path / "runtime-database",
    )

    assert BootstrapComposeSecretsCommand().handle(args) is False

    console.print_error.assert_called_once_with("invalid bundle", title="Bootstrap Failed")

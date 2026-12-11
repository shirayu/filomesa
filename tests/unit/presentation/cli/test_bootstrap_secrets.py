"""Tests for the deployment secret bundle bootstrap command."""

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import SecretBundle, SecretBundleScope
from filomesa.presentation.cli.bootstrap import secrets as command_module
from filomesa.presentation.cli.bootstrap.secrets import BootstrapSecretsCommand


def test_bootstrap_secrets_command_reports_ready_bundle(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    console = MagicMock()
    bundle = SecretBundle(root=tmp_path / "secrets", version="v1", files=("one", "two"))

    def prepare(_directory: Path, _scope: SecretBundleScope) -> SecretBundle:
        return bundle

    monkeypatch.setattr(command_module, "ensure_secret_bundle", prepare)
    monkeypatch.setattr(command_module, "rich_console", console)

    assert (
        BootstrapSecretsCommand().handle(
            Namespace(directory=tmp_path / "secrets", scope=SecretBundleScope.RUNTIME.value)
        )
        is True
    )

    console.print_success.assert_called_once_with(
        f"Secret bundle v1 is ready at {tmp_path / 'secrets'}.",
        title="Bootstrap Secrets",
    )
    console.print_plain.assert_called_once_with("files=2")


def test_bootstrap_secrets_command_reports_application_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    console = MagicMock()
    error = AppException(ServerErrorCode.CONFIGURATION_ERROR, message="invalid bundle")

    def fail(_directory: Path, _scope: SecretBundleScope) -> SecretBundle:
        raise error

    monkeypatch.setattr(command_module, "ensure_secret_bundle", fail)
    monkeypatch.setattr(command_module, "rich_console", console)

    assert (
        BootstrapSecretsCommand().handle(
            Namespace(directory=tmp_path / "secrets", scope=SecretBundleScope.RUNTIME.value)
        )
        is False
    )

    console.print_error.assert_called_once_with("invalid bundle", title="Bootstrap Failed")


def test_bootstrap_secrets_command_hides_os_error_details(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    console = MagicMock()

    def fail(_directory: Path, _scope: SecretBundleScope) -> SecretBundle:
        raise OSError("secret path details")

    monkeypatch.setattr(command_module, "ensure_secret_bundle", fail)
    monkeypatch.setattr(command_module, "rich_console", console)

    assert (
        BootstrapSecretsCommand().handle(
            Namespace(directory=tmp_path / "secrets", scope=SecretBundleScope.RUNTIME.value)
        )
        is False
    )

    console.print_error.assert_called_once_with(
        "Could not prepare the secret bundle.",
        title="Bootstrap Failed",
    )

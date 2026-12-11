"""Behavioral coverage for the object-storage provisioning CLI command."""

from __future__ import annotations

from argparse import Namespace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.storage import provisioning as provisioning_module
from filomesa.presentation.cli.storage import provision as command_module
from filomesa.presentation.cli.storage.provision import ProvisionStorageCommand


def test_storage_provision_command_provisions_bucket_with_environment_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = SimpleNamespace(bucket="media")
    retry = SimpleNamespace(max_attempts=3, retry_interval_seconds=2)
    client = object()
    provision = MagicMock()
    console = MagicMock()
    monkeypatch.setattr(provisioning_module, "StorageProvisioningSettings", MagicMock(return_value=settings))
    monkeypatch.setattr(provisioning_module, "StorageProvisioningRetrySettings", MagicMock(return_value=retry))
    monkeypatch.setattr(provisioning_module, "create_s3_client", MagicMock(return_value=client))
    monkeypatch.setattr(provisioning_module, "provision_storage", provision)
    monkeypatch.setattr(command_module, "rich_console", console)

    assert ProvisionStorageCommand().handle(Namespace()) is True

    provision.assert_called_once_with(
        client,
        bucket="media",
        max_attempts=3,
        retry_interval_seconds=2,
    )
    console.print_success.assert_called_once()


def test_storage_provision_command_rejects_invalid_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setattr(command_module, "rich_console", console)
    error = ValidationError.from_exception_data(
        "StorageProvisioningSettings",
        [{"type": "missing", "loc": ("bucket",), "input": {}}],
    )
    monkeypatch.setattr(provisioning_module, "StorageProvisioningSettings", MagicMock(side_effect=error))

    assert ProvisionStorageCommand().handle(Namespace()) is False
    console.print_error.assert_called_once_with(
        "Storage provisioning settings are invalid or incomplete.",
        title="Storage Configuration Error",
    )


def test_storage_provision_command_maps_storage_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = SimpleNamespace(bucket="media")
    retry = SimpleNamespace(max_attempts=1, retry_interval_seconds=0)
    console = MagicMock()
    monkeypatch.setattr(provisioning_module, "StorageProvisioningSettings", MagicMock(return_value=settings))
    monkeypatch.setattr(provisioning_module, "StorageProvisioningRetrySettings", MagicMock(return_value=retry))
    monkeypatch.setattr(
        provisioning_module,
        "create_s3_client",
        MagicMock(side_effect=AppException(MediaErrorCode.STORAGE_ERROR, message="storage unavailable")),
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    assert ProvisionStorageCommand().handle(Namespace()) is False
    console.print_error.assert_called_once_with("storage unavailable", title="Storage Provisioning Failed")

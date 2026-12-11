"""Tests for the explicit storage write-health CLI command."""

import argparse
from unittest.mock import MagicMock
from uuid import UUID

import pytest
from pydantic import SecretStr

from filomesa.domain.services.media_storage import (
    StorageWriteHealthResult,
    StorageWriteHealthStatus,
)
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.infrastructure.config.models import StorageSettings
from filomesa.presentation.cli.storage.write_health import WriteStorageHealthCommand


def _storage_settings() -> StorageSettings:
    return StorageSettings(
        bucket="runtime-bucket",
        endpoint_url="https://storage.example",
        access_key_id=SecretStr("access"),
        secret_access_key=SecretStr("secret"),
        region="auto",
        presigned_url_expires_seconds=3600,
    )


@pytest.mark.parametrize(
    ("status", "expected"),
    [(StorageWriteHealthStatus.OK, True), (StorageWriteHealthStatus.WRITE_FAILED, False)],
)
def test_write_health_cli_returns_probe_status(
    status: StorageWriteHealthStatus,
    expected: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from filomesa.infrastructure import console
    from filomesa.infrastructure.storage.s3 import S3StorageService
    from filomesa.presentation.cli.storage import write_health

    async def check_write_health(_: S3StorageService) -> StorageWriteHealthResult:
        if status is StorageWriteHealthStatus.WRITE_FAILED:
            return StorageWriteHealthResult.from_failure(
                status,
                probe_key=MediaKeyBuilder.write_health_probe(UUID("00000000-0000-4000-8000-000000000001")),
                provider_error_code="AccessDenied",
                cause_type="ProviderError",
            )
        return StorageWriteHealthResult(status=status)

    monkeypatch.setattr(write_health, "resolve_storage_settings", _storage_settings)
    monkeypatch.setattr(S3StorageService, "check_write_health", check_write_health)
    monkeypatch.setattr(console.rich_console, "print_success", MagicMock())
    monkeypatch.setattr(console.rich_console, "print_error", MagicMock())

    assert WriteStorageHealthCommand().handle(argparse.Namespace()) is expected


def test_write_health_cli_hides_configuration_exception_details(monkeypatch: pytest.MonkeyPatch) -> None:
    from filomesa.infrastructure import console
    from filomesa.presentation.cli.storage import write_health

    error = ValueError("SECRET_SENTINEL")
    monkeypatch.setattr(write_health, "resolve_storage_settings", MagicMock(side_effect=error))
    print_error = MagicMock()
    monkeypatch.setattr(console.rich_console, "print_error", print_error)

    assert WriteStorageHealthCommand().handle(argparse.Namespace()) is False
    rendered = str(print_error.call_args)
    assert "SECRET_SENTINEL" not in rendered
    assert "Storage Configuration Error" in rendered


def test_write_health_cli_omits_absent_failure_details(monkeypatch: pytest.MonkeyPatch) -> None:
    from filomesa.infrastructure import console
    from filomesa.infrastructure.storage.s3 import S3StorageService
    from filomesa.presentation.cli.storage import write_health

    async def check_write_health(_: S3StorageService) -> StorageWriteHealthResult:
        return StorageWriteHealthResult.from_failure(
            StorageWriteHealthStatus.INTERNAL_ERROR,
            probe_key=None,
            provider_error_code=None,
            cause_type=None,
        )

    monkeypatch.setattr(write_health, "resolve_storage_settings", _storage_settings)
    monkeypatch.setattr(S3StorageService, "check_write_health", check_write_health)
    print_error = MagicMock()
    monkeypatch.setattr(console.rich_console, "print_error", print_error)

    assert WriteStorageHealthCommand().handle(argparse.Namespace()) is False
    message = print_error.call_args.args[0]
    assert message == f"Status: {StorageWriteHealthStatus.INTERNAL_ERROR.value}"

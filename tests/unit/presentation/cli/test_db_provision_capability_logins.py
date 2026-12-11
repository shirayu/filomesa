"""Tests for the combined database capability login provisioning command."""

from __future__ import annotations

from argparse import Namespace
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.bootstrap.secret_bundle import (
    RuntimeDatabaseCredential,
    SecretBundleScope,
    ensure_secret_bundle,
)
from filomesa.presentation.cli.db import provision_capability_logins as command_module
from filomesa.presentation.cli.db.provision_capability_logins import ProvisionCapabilityLoginsCommand


def test_provision_capability_logins_reads_separate_owner_only_inputs(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls: list[tuple[str, str, str]] = []

    async def fake_provision_runtime_login(
        provisioning_url: str,
        *,
        credential: RuntimeDatabaseCredential,
    ) -> object:
        calls.append(("runtime", provisioning_url, credential.login))
        assert credential.password == SecretStr("runtime-secret-1")
        return object()

    async def fake_provision_operator_login(
        provisioning_url: str,
        *,
        credential: RuntimeDatabaseCredential,
    ) -> object:
        calls.append(("operator", provisioning_url, credential.login))
        assert credential.password == SecretStr("operator-secret")
        return object()

    provisioning_url_file = tmp_path / "provisioning-url"
    provisioning_url_file.write_text("postgresql+asyncpg://owner:secret@db:5432/filomesa", encoding="utf-8")
    provisioning_url_file.chmod(0o600)
    operator_url_file = tmp_path / "operator-url"
    operator_url_file.write_text(
        "postgresql+asyncpg://filomesa_operator_app:operator-secret@db:5432/filomesa",
        encoding="utf-8",
    )
    operator_url_file.chmod(0o600)
    secret_bundle = tmp_path / "secrets"
    values = iter(f"runtime-secret-{index}" for index in range(20))
    ensure_secret_bundle(secret_bundle, SecretBundleScope.PROVISIONING, generator=lambda: next(values))
    console = MagicMock()
    monkeypatch.setattr(
        "filomesa.infrastructure.database.capability_role_provisioning.provision_runtime_login",
        fake_provision_runtime_login,
    )
    monkeypatch.setattr(
        "filomesa.infrastructure.database.capability_role_provisioning.provision_operator_login",
        fake_provision_operator_login,
    )
    monkeypatch.setattr(command_module, "rich_console", console)

    result = ProvisionCapabilityLoginsCommand().handle(
        Namespace(
            provisioning_url_file=provisioning_url_file,
            operator_url_file=operator_url_file,
            secret_bundle=secret_bundle,
        )
    )

    assert result is True
    assert calls == [
        ("runtime", "postgresql+asyncpg://owner:secret@db:5432/filomesa", "filomesa_runtime_app"),
        ("operator", "postgresql+asyncpg://owner:secret@db:5432/filomesa", "filomesa_operator_app"),
    ]
    console.print_success.assert_called_once_with(
        "Runtime and operator database logins provisioned.",
        title="Database Capability Logins",
    )
    console.print_plain.assert_not_called()


@pytest.mark.parametrize(
    "operator_url",
    [
        "not a database URL",
        "postgresql+asyncpg://wrong-login:secret@db:5432/filomesa",
        "postgresql+asyncpg://filomesa_operator_app@db:5432/filomesa",
    ],
)
def test_read_operator_database_credential_rejects_invalid_contract(operator_url: str, tmp_path: Path) -> None:
    operator_url_file = tmp_path / "operator-url"
    operator_url_file.write_text(operator_url, encoding="utf-8")
    operator_url_file.chmod(0o600)

    with pytest.raises(AppException, match="Operator database URL"):
        command_module._read_operator_database_credential(operator_url_file)


def test_provision_capability_logins_reports_invalid_operator_input(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    provisioning_url_file = tmp_path / "provisioning-url"
    provisioning_url_file.write_text("postgresql+asyncpg://owner:secret@db:5432/filomesa", encoding="utf-8")
    provisioning_url_file.chmod(0o600)
    operator_url_file = tmp_path / "operator-url"
    operator_url_file.write_text("not a database URL", encoding="utf-8")
    operator_url_file.chmod(0o600)
    secret_bundle = tmp_path / "secrets"
    ensure_secret_bundle(
        secret_bundle,
        SecretBundleScope.PROVISIONING,
        generator=iter(f"secret-{index}" for index in range(20)).__next__,
    )
    console = MagicMock()
    monkeypatch.setattr(command_module, "rich_console", console)

    assert (
        ProvisionCapabilityLoginsCommand().handle(
            Namespace(
                provisioning_url_file=provisioning_url_file,
                operator_url_file=operator_url_file,
                secret_bundle=secret_bundle,
            )
        )
        is False
    )
    console.print_error.assert_called_once()

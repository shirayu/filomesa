"""Tests for explicit file and argument resolution in setup CLI commands."""

from __future__ import annotations

import argparse
from argparse import Namespace
from pathlib import Path
from types import SimpleNamespace
from typing import Never
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.presentation.cli.db import provision as provision_module
from filomesa.presentation.cli.setup import claim as claim_module
from filomesa.presentation.cli.setup.claim import SetupClaimCommand
from filomesa.presentation.cli.setup.server import SetupServerCommand


def _raise_unreadable(*_args: object, **_kwargs: object) -> Never:
    raise AppException(SetupErrorCode.CLAIM_REJECTED, "unreadable")


def _fake_setup_app(**_kwargs: object) -> SimpleNamespace:
    return SimpleNamespace(state=SimpleNamespace())


def test_provision_database_url_resolver_rejects_ambiguous_and_missing_sources() -> None:
    console = MagicMock()
    original_console = provision_module.rich_console
    provision_module.rich_console = console
    try:
        assert (
            provision_module._resolve_database_url(
                Namespace(database_url="postgresql+asyncpg://db/app", database_url_file=Path("url"))
            )
            is None
        )
        assert provision_module._resolve_database_url(Namespace()) is None
    finally:
        provision_module.rich_console = original_console

    assert console.print_error.call_count == 2


def test_provision_parser_separates_verify_only_from_initialize_if_empty() -> None:
    parser = argparse.ArgumentParser()
    provision_module.ProvisionCommand().add_arguments(parser)

    verify_args = parser.parse_args(["--verify-existing"])
    initialize_args = parser.parse_args(["--initialize-if-empty"])
    assert verify_args.verify_existing is True
    assert verify_args.initialize_if_empty is False
    assert initialize_args.verify_existing is False
    assert initialize_args.initialize_if_empty is True

    with pytest.raises(SystemExit):
        parser.parse_args(["--verify-existing", "--initialize-if-empty"])


def test_provision_database_url_resolver_reads_owner_only_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    database_url_file = tmp_path / "database-url"
    database_url_file.write_text("postgresql+asyncpg://db/from-file", encoding="utf-8")
    database_url_file.chmod(0o600)

    assert provision_module._resolve_database_url(Namespace(database_url_file=database_url_file)) == (
        "postgresql+asyncpg://db/from-file"
    )


def test_provision_database_url_resolver_hides_file_read_error(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)
    monkeypatch.setattr(provision_module, "read_owner_only_value", _raise_unreadable)

    assert provision_module._resolve_database_url(Namespace(database_url_file=Path("url"))) is None
    console.print_error.assert_called_once()


def test_provision_epoch_resolver_reads_file_and_hides_file_read_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    epoch_file = tmp_path / "epoch"
    epoch_file.write_text("epoch-secret", encoding="utf-8")
    epoch_file.chmod(0o600)
    assert provision_module._resolve_epoch_secret(Namespace(epoch_token_file=epoch_file)) == "epoch-secret"

    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)
    monkeypatch.setattr(provision_module, "read_owner_only_value", _raise_unreadable)
    assert provision_module._resolve_epoch_secret(Namespace(epoch_token_file=Path("epoch"))) is None
    console.print_error.assert_called_once()


@pytest.mark.asyncio
async def test_verify_existing_database_requires_current_schema_and_installation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = MagicMock()
    manager.check_migration_head = AsyncMock(return_value=SimpleNamespace(is_current=True))
    manager.check_schema = AsyncMock(return_value=SimpleNamespace(has_drift=False))
    manager.check_installation_state = AsyncMock(return_value=object())
    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)

    assert await provision_module._verify_existing_database(manager) is True
    console.print_success.assert_called_once()

    manager.check_migration_head.return_value = DatabaseMigrationState(
        status=MigrationHeadStatus.UNKNOWN,
        expected_head="6a1b2c3d4e5f",
        current_revisions=("c4d5e6f7a8b9",),
    )
    assert await provision_module._verify_existing_database(manager) is False
    error_message = console.print_error.call_args.args[0]
    assert "Status: unknown" in error_message
    assert "Expected revision: 6a1b2c3d4e5f" in error_message
    assert "Actual revision: c4d5e6f7a8b9" in error_message
    assert "rebuild the application image" in error_message
    assert "No migration or repair was applied." in error_message


@pytest.mark.asyncio
async def test_verify_existing_database_reports_schema_drift_and_missing_installation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = MagicMock()
    manager.check_migration_head = AsyncMock(return_value=SimpleNamespace(is_current=True))
    manager.check_schema = AsyncMock(return_value=SimpleNamespace(has_drift=True, remediation_message=lambda: "repair"))
    manager.check_installation_state = AsyncMock(return_value=None)
    manager.check_schema.return_value.log_all = MagicMock()
    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)

    assert await provision_module._verify_existing_database(manager) is False

    message = console.print_error.call_args.args[0]
    assert "Database schema differs from the current schema" in message
    assert "Database installation state is missing" in message
    manager.check_schema.return_value.log_all.assert_called_once_with()


@pytest.mark.asyncio
async def test_verify_existing_mode_does_not_initialize_or_check_database_emptiness() -> None:
    manager = MagicMock()
    manager.is_database_empty = AsyncMock()
    manager.initialize_database = AsyncMock()
    with patch.object(provision_module, "_verify_existing_database", new=AsyncMock(return_value=False)):
        assert await provision_module._provision_or_verify(manager, Namespace(verify_existing=True)) is False

    manager.is_database_empty.assert_not_awaited()
    manager.initialize_database.assert_not_awaited()


@pytest.mark.asyncio
async def test_initialize_if_empty_verifies_nonempty_database_without_retrying_initialization() -> None:
    manager = MagicMock()
    manager.is_database_empty = AsyncMock(return_value=False)
    manager.initialize_database = AsyncMock()
    with patch.object(provision_module, "_verify_existing_database", new=AsyncMock(return_value=False)) as verify:
        assert await provision_module._provision_or_verify(manager, Namespace(initialize_if_empty=True)) is False

    manager.is_database_empty.assert_awaited_once_with()
    verify.assert_awaited_once_with(manager)
    manager.initialize_database.assert_not_awaited()


@pytest.mark.asyncio
async def test_initialize_if_empty_reports_database_probe_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    manager = MagicMock()
    manager.is_database_empty = AsyncMock(side_effect=RuntimeError("connection unavailable"))
    manager.initialize_database = AsyncMock()
    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)

    assert await provision_module._provision_or_verify(manager, Namespace(initialize_if_empty=True)) is False

    console.print_error.assert_called_once()
    assert console.print_error.call_args.kwargs["title"] == "Database Initialization Check Failed"
    manager.initialize_database.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("initialized", [None, object()])
async def test_provision_fresh_or_empty_database_reports_initialization_result(
    monkeypatch: pytest.MonkeyPatch,
    initialized: object | None,
) -> None:
    manager = MagicMock()
    manager.is_database_empty = AsyncMock(return_value=True)
    manager.initialize_database = AsyncMock(return_value=initialized)
    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)

    assert await provision_module._provision_or_verify(manager, Namespace(initialize_if_empty=True)) is (
        initialized is not None
    )
    manager.initialize_database.assert_awaited_once_with()
    assert console.print_success.call_count == (1 if initialized is not None else 0)


def test_provision_returns_false_when_database_url_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setattr(provision_module, "rich_console", console)

    from filomesa.presentation.cli.db.provision import ProvisionCommand

    assert ProvisionCommand().handle(Namespace()) is False
    console.print_error.assert_called_once()


def test_setup_claim_database_url_resolver_rejects_ambiguous_missing_and_unreadable_sources(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    console = MagicMock()
    monkeypatch.setattr(claim_module, "rich_console", console)
    assert (
        SetupClaimCommand._resolve_database_url(
            Namespace(database_url="postgresql+asyncpg://db/app", database_url_file=Path("url"))
        )
        is None
    )
    assert SetupClaimCommand._resolve_database_url(Namespace()) is None
    monkeypatch.setattr(claim_module, "read_owner_only_value", _raise_unreadable)
    assert SetupClaimCommand._resolve_database_url(Namespace(database_url_file=Path("url"))) is None
    assert console.print_error.call_count == 3


def test_setup_claim_command_returns_false_when_database_url_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    console = MagicMock()
    monkeypatch.setattr(claim_module, "rich_console", console)

    assert SetupClaimCommand().handle(Namespace()) is False
    console.print_error.assert_called_once()


def test_setup_server_command_rejects_missing_and_ambiguous_database_sources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    parser = argparse.ArgumentParser()
    SetupServerCommand().add_arguments(parser)
    console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.setup.server.rich_console", console)
    static_dir = tmp_path / "static"
    assert SetupServerCommand().handle(parser.parse_args(["--static-dir", str(static_dir)])) is False
    assert (
        SetupServerCommand().handle(
            parser.parse_args(["postgresql+asyncpg://db/app", "--database-url-file", str(tmp_path / "url")])
        )
        is False
    )
    assert console.print_error.call_count == 2


def test_setup_server_command_reads_database_url_file_and_hides_read_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    parser = argparse.ArgumentParser()
    SetupServerCommand().add_arguments(parser)
    url_file = tmp_path / "runtime-url"
    url_file.write_text("postgresql+asyncpg://db/app", encoding="utf-8")
    url_file.chmod(0o600)
    server = MagicMock()
    monkeypatch.setattr("filomesa.presentation.setup_server.app_factory.create_setup_app", _fake_setup_app)
    monkeypatch.setattr("uvicorn.Config", MagicMock())
    monkeypatch.setattr("uvicorn.Server", MagicMock(return_value=server))
    monkeypatch.setattr("filomesa.presentation.cli.setup.server.rich_console", MagicMock())

    assert SetupServerCommand().handle(parser.parse_args(["--database-url-file", str(url_file)])) is True

    console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.setup.server.rich_console", console)
    monkeypatch.setattr("filomesa.presentation.cli.setup.server.read_owner_only_value", _raise_unreadable)
    assert SetupServerCommand().handle(parser.parse_args(["--database-url-file", str(url_file)])) is False
    console.print_error.assert_called_once()

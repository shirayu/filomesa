"""Current database artifact repair contract tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.migration_operations import (
    ArtifactRepairRequest,
    _repair_current_database_artifacts,
    repair_current_database_artifacts,
)
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus

_HEAD = "f2a6c9d1e4b7"
_OLDER = "20260801_0001"


@pytest.mark.asyncio
async def test_artifact_repair_rejects_missing_quiesced_confirmation_before_opening_database() -> None:
    db_manager = MagicMock()

    with pytest.raises(AppException) as exc_info:
        await repair_current_database_artifacts(db_manager, ArtifactRepairRequest())

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_CONFIRMATION_REQUIRED
    assert db_manager.mock_calls == []


def test_current_artifact_repair_reinstalls_and_verifies_the_current_target() -> None:
    connection = MagicMock()
    config_path = MagicMock()
    current_state = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head=_HEAD,
        current_revisions=(_HEAD,),
    )
    manager = MagicMock()
    manager.attach_mock(MagicMock(), "authority")
    manager.attach_mock(MagicMock(), "lock")
    manager.attach_mock(MagicMock(return_value=current_state), "revision")
    manager.attach_mock(MagicMock(), "install")
    manager.attach_mock(MagicMock(), "normalize")
    manager.attach_mock(MagicMock(return_value=()), "target")
    manager.attach_mock(MagicMock(), "version")

    with (
        patch(
            "filomesa.infrastructure.database.migration_operations._require_provisioning_authority",
            manager.authority,
        ),
        patch("filomesa.infrastructure.database.migration_operations._acquire_migration_lock", manager.lock),
        patch(
            "filomesa.infrastructure.database.migration_operations.inspect_database_migration_state",
            manager.revision,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations.install_current_database_artifacts",
            manager.install,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations.normalize_migration_version_permissions",
            manager.normalize,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations._current_database_target_issues",
            manager.target,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations._assert_version_table_contract",
            manager.version,
        ),
    ):
        result = _repair_current_database_artifacts(connection, config_path=config_path)

    assert result.current_revision == _HEAD
    assert result.verified is True
    assert manager.mock_calls == [
        call.authority(connection),
        call.lock(connection),
        call.revision(connection, config_path),
        call.install(connection),
        call.normalize(connection),
        call.target(connection),
        call.version(connection, target_revision=_HEAD),
    ]


def test_current_artifact_repair_requires_the_repository_head() -> None:
    connection = MagicMock()
    older_state = DatabaseMigrationState(
        status=MigrationHeadStatus.KNOWN_OLDER,
        expected_head=_HEAD,
        current_revisions=(_OLDER,),
    )

    with (
        patch("filomesa.infrastructure.database.migration_operations._require_provisioning_authority"),
        patch("filomesa.infrastructure.database.migration_operations._acquire_migration_lock"),
        patch(
            "filomesa.infrastructure.database.migration_operations.inspect_database_migration_state",
            return_value=older_state,
        ),
        patch("filomesa.infrastructure.database.migration_operations.install_current_database_artifacts") as install,
        pytest.raises(AppException) as exc_info,
    ):
        _repair_current_database_artifacts(connection, config_path=MagicMock())

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    assert "task db:upgrade" in (exc_info.value.message or "")
    install.assert_not_called()


@pytest.mark.asyncio
async def test_repair_current_database_artifacts_confirmed_opens_a_transaction_and_runs_sync() -> None:
    """The public async wrapper must open a transaction and route through run_sync."""
    connection = MagicMock()
    run_sync = AsyncMock(return_value="repair-result")
    db_manager = MagicMock()
    db_manager.engine.begin.return_value.__aenter__ = AsyncMock(return_value=connection)
    db_manager.engine.begin.return_value.__aexit__ = AsyncMock(return_value=False)
    connection.run_sync = run_sync

    result = await repair_current_database_artifacts(db_manager, ArtifactRepairRequest(confirm_quiesced=True))

    assert result == "repair-result"
    db_manager.engine.begin.assert_called_once()
    run_sync.assert_awaited_once()


def test_repair_current_database_artifacts_rejects_outstanding_target_issues_after_reinstall() -> None:
    connection = MagicMock()
    config_path = MagicMock()
    current_state = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head=_HEAD,
        current_revisions=(_HEAD,),
    )

    with (
        patch("filomesa.infrastructure.database.migration_operations._require_provisioning_authority"),
        patch("filomesa.infrastructure.database.migration_operations._acquire_migration_lock"),
        patch(
            "filomesa.infrastructure.database.migration_operations.inspect_database_migration_state",
            return_value=current_state,
        ),
        patch("filomesa.infrastructure.database.migration_operations.install_current_database_artifacts"),
        patch("filomesa.infrastructure.database.migration_operations.normalize_migration_version_permissions"),
        patch(
            "filomesa.infrastructure.database.migration_operations._current_database_target_issues",
            return_value=("schema drift: something",),
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations._assert_version_table_contract"
        ) as version_contract,
        pytest.raises(AppException) as exc_info,
    ):
        _repair_current_database_artifacts(connection, config_path=config_path)

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    assert "schema drift" in (exc_info.value.message or "")
    version_contract.assert_not_called()

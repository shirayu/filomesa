"""Operator database migration workflow contract tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.migration_operations import (
    MigrationApplyRequest,
    MigrationPlanResult,
    _apply_database_migration,
    _require_provisioning_authority,
    apply_database_migration,
)
from filomesa.infrastructure.database.migrations import (
    DatabaseMigrationState,
    MigrationHeadStatus,
)

_HEAD = "f2a6c9d1e4b7"
_OLDER = "20260801_0001"


def test_provisioning_authority_rejects_runtime_shaped_identity() -> None:
    connection = MagicMock()
    connection.execute.return_value.one.return_value = ("runtime_login", "runtime_login", False, False)

    with pytest.raises(AppException) as exc_info:
        _require_provisioning_authority(connection)

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_AUTHORITY_REQUIRED


def test_provisioning_authority_accepts_database_owner_with_public_schema_create() -> None:
    connection = MagicMock()
    connection.execute.return_value.one.return_value = ("provisioning", "provisioning", True, True)

    assert _require_provisioning_authority(connection) == "provisioning"


@pytest.mark.asyncio
async def test_migration_apply_rejects_missing_quiesced_confirmation_before_opening_database() -> None:
    db_manager = MagicMock()

    with pytest.raises(AppException) as exc_info:
        await apply_database_migration(db_manager, MigrationApplyRequest())

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_CONFIRMATION_REQUIRED
    assert db_manager.mock_calls == []


def test_current_migration_apply_does_not_execute_or_normalize_migration() -> None:
    connection = MagicMock()
    current_plan = MigrationPlanResult(
        current_revision=_HEAD,
        target_head=_HEAD,
        pending_revisions=(),
    )

    with (
        patch("filomesa.infrastructure.database.migration_operations._require_provisioning_authority"),
        patch("filomesa.infrastructure.database.migration_operations._acquire_migration_lock"),
        patch(
            "filomesa.infrastructure.database.migration_operations._plan_database_migration",
            return_value=current_plan,
        ),
        patch("filomesa.infrastructure.database.migration_operations.upgrade_database_to_head") as upgrade,
        patch(
            "filomesa.infrastructure.database.migration_operations.normalize_migration_version_permissions"
        ) as normalize,
    ):
        result = _apply_database_migration(connection, config_path=MagicMock())

    assert result.previous_revision == _HEAD
    assert result.applied_revisions == ()
    assert result.current_revision == _HEAD
    upgrade.assert_not_called()
    normalize.assert_not_called()


def test_migration_apply_runs_upgrade_before_independent_post_checks() -> None:
    connection = MagicMock()
    config_path = MagicMock()
    plan = MigrationPlanResult(
        current_revision=_OLDER,
        target_head=_HEAD,
        pending_revisions=(_HEAD,),
    )
    current_state = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head=_HEAD,
        current_revisions=(_HEAD,),
    )
    manager = MagicMock()
    manager.attach_mock(MagicMock(), "authority")
    manager.attach_mock(MagicMock(), "lock")
    manager.attach_mock(MagicMock(return_value=plan), "plan")
    manager.attach_mock(MagicMock(), "upgrade")
    manager.attach_mock(MagicMock(), "normalize")
    manager.attach_mock(MagicMock(return_value=current_state), "revision")
    manager.attach_mock(MagicMock(return_value=()), "target")
    manager.attach_mock(MagicMock(), "permissions")

    with (
        patch(
            "filomesa.infrastructure.database.migration_operations._require_provisioning_authority",
            manager.authority,
        ),
        patch("filomesa.infrastructure.database.migration_operations._acquire_migration_lock", manager.lock),
        patch(
            "filomesa.infrastructure.database.migration_operations._plan_database_migration",
            manager.plan,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations.upgrade_database_to_head",
            manager.upgrade,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations.normalize_migration_version_permissions",
            manager.normalize,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations.inspect_database_migration_state",
            manager.revision,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations._current_database_target_issues",
            manager.target,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations._assert_version_table_contract",
            manager.permissions,
        ),
    ):
        result = _apply_database_migration(connection, config_path=config_path)

    assert result.applied_revisions == (_HEAD,)
    assert manager.mock_calls == [
        call.authority(connection),
        call.lock(connection),
        call.plan(connection, config_path=config_path, authority_checked=True),
        call.upgrade(connection, config_path),
        call.normalize(connection),
        call.revision(connection, config_path),
        call.target(connection),
        call.permissions(connection, target_revision=_HEAD),
    ]


def test_migration_apply_rejects_a_post_upgrade_state_that_is_not_head() -> None:
    """A successful upgrade call is not trusted: the recorded revision is read back."""
    connection = MagicMock()
    plan = MigrationPlanResult(
        current_revision=_OLDER,
        target_head=_HEAD,
        pending_revisions=(_HEAD,),
    )
    behind_state = DatabaseMigrationState(
        status=MigrationHeadStatus.KNOWN_OLDER,
        expected_head=_HEAD,
        current_revisions=(_OLDER,),
    )

    with (
        patch("filomesa.infrastructure.database.migration_operations._require_provisioning_authority"),
        patch("filomesa.infrastructure.database.migration_operations._acquire_migration_lock"),
        patch(
            "filomesa.infrastructure.database.migration_operations._plan_database_migration",
            return_value=plan,
        ),
        patch("filomesa.infrastructure.database.migration_operations.upgrade_database_to_head"),
        patch("filomesa.infrastructure.database.migration_operations.normalize_migration_version_permissions"),
        patch(
            "filomesa.infrastructure.database.migration_operations.inspect_database_migration_state",
            return_value=behind_state,
        ),
        patch("filomesa.infrastructure.database.migration_operations._current_database_target_issues") as target_issues,
        patch(
            "filomesa.infrastructure.database.migration_operations._assert_version_table_contract"
        ) as version_contract,
        pytest.raises(AppException) as exc_info,
    ):
        _apply_database_migration(connection, config_path=MagicMock())

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    # The remaining post-checks must not run once the head read-back already failed.
    target_issues.assert_not_called()
    version_contract.assert_not_called()


def test_migration_apply_rejects_outstanding_target_issues_before_the_version_readback() -> None:
    connection = MagicMock()
    plan = MigrationPlanResult(
        current_revision=_OLDER,
        target_head=_HEAD,
        pending_revisions=(_HEAD,),
    )
    current_state = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head=_HEAD,
        current_revisions=(_HEAD,),
    )

    with (
        patch("filomesa.infrastructure.database.migration_operations._require_provisioning_authority"),
        patch("filomesa.infrastructure.database.migration_operations._acquire_migration_lock"),
        patch(
            "filomesa.infrastructure.database.migration_operations._plan_database_migration",
            return_value=plan,
        ),
        patch("filomesa.infrastructure.database.migration_operations.upgrade_database_to_head"),
        patch("filomesa.infrastructure.database.migration_operations.normalize_migration_version_permissions"),
        patch(
            "filomesa.infrastructure.database.migration_operations.inspect_database_migration_state",
            return_value=current_state,
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations._current_database_target_issues",
            return_value=("schema drift: something",),
        ),
        patch(
            "filomesa.infrastructure.database.migration_operations._assert_version_table_contract"
        ) as version_contract,
        pytest.raises(AppException) as exc_info,
    ):
        _apply_database_migration(connection, config_path=MagicMock())

    assert exc_info.value.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
    assert "schema drift" in (exc_info.value.message or "")
    version_contract.assert_not_called()


@pytest.mark.asyncio
async def test_migration_apply_confirmed_opens_a_transaction_and_runs_sync() -> None:
    """The public async wrapper must open a transaction and route through run_sync."""
    connection = MagicMock()
    run_sync = AsyncMock(return_value="apply-result")
    db_manager = MagicMock()
    db_manager.engine.begin.return_value.__aenter__ = AsyncMock(return_value=connection)
    db_manager.engine.begin.return_value.__aexit__ = AsyncMock(return_value=False)
    connection.run_sync = run_sync

    result = await apply_database_migration(db_manager, MigrationApplyRequest(confirm_quiesced=True))

    assert result == "apply-result"
    db_manager.engine.begin.assert_called_once()
    run_sync.assert_awaited_once()

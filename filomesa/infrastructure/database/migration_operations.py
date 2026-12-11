"""Explicit operator workflows for upgrading retained databases."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Connection

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.current_artifacts import install_current_database_artifacts
from filomesa.infrastructure.database.migration_contracts import (
    ArtifactRepairRequest,
    ArtifactRepairResult,
    MigrationApplyRequest,
    MigrationApplyResult,
    MigrationPlanResult,
)
from filomesa.infrastructure.database.migration_target_verification import (
    acquire_migration_lock as _acquire_migration_lock,
)
from filomesa.infrastructure.database.migration_target_verification import (
    assert_version_table_contract as _assert_version_table_contract,
)
from filomesa.infrastructure.database.migration_target_verification import (
    current_database_target_issues as _current_database_target_issues,
)
from filomesa.infrastructure.database.migration_target_verification import (
    require_provisioning_authority as _require_provisioning_authority,
)
from filomesa.infrastructure.database.migrations import (
    ALEMBIC_CONFIG_PATH,
    MigrationHeadStatus,
    format_migration_head_failure,
    inspect_database_migration_state,
    migration_path_to_head,
    normalize_migration_version_permissions,
    upgrade_database_to_head,
)


async def plan_database_migration(
    db_manager: DatabaseManager,
    *,
    config_path: Path = ALEMBIC_CONFIG_PATH,
) -> MigrationPlanResult:
    """Read the database revision and repository graph without a lock."""
    async with db_manager.engine.connect() as async_connection:
        return await async_connection.run_sync(
            lambda connection: _plan_database_migration(connection, config_path=config_path)
        )


async def apply_database_migration(
    db_manager: DatabaseManager,
    request: MigrationApplyRequest,
    *,
    config_path: Path = ALEMBIC_CONFIG_PATH,
) -> MigrationApplyResult:
    """Atomically upgrade a quiesced database through the sole Alembic path."""
    if not request.confirm_quiesced:
        raise AppException(
            DatabaseErrorCode.MIGRATION_CONFIRMATION_REQUIRED,
            "Migration apply requires confirmation that application traffic and background writers are stopped",
        )
    async with db_manager.engine.begin() as async_connection:
        return await async_connection.run_sync(
            lambda connection: _apply_database_migration(connection, request=request, config_path=config_path)
        )


async def repair_current_database_artifacts(
    db_manager: DatabaseManager,
    request: ArtifactRepairRequest,
    *,
    config_path: Path = ALEMBIC_CONFIG_PATH,
) -> ArtifactRepairResult:
    """Reinstall current artifacts on a quiesced, already-current database."""
    if not request.confirm_quiesced:
        raise AppException(
            DatabaseErrorCode.MIGRATION_CONFIRMATION_REQUIRED,
            "Current database artifact repair requires confirmation that application traffic and background "
            "writers are stopped",
        )
    async with db_manager.engine.begin() as async_connection:
        return await async_connection.run_sync(
            lambda connection: _repair_current_database_artifacts(connection, config_path=config_path)
        )


def _plan_database_migration(
    connection: Connection,
    *,
    config_path: Path,
    authority_checked: bool = False,
) -> MigrationPlanResult:
    if not authority_checked:
        _require_provisioning_authority(connection)
    state = inspect_database_migration_state(connection, config_path)
    if state.status not in {MigrationHeadStatus.CURRENT, MigrationHeadStatus.KNOWN_OLDER}:
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            format_migration_head_failure(state),
        )
    current_revision = state.current_revisions[0]
    pending_revisions = migration_path_to_head(current_revision, config_path)
    return MigrationPlanResult(
        current_revision=current_revision,
        target_head=state.expected_head,
        pending_revisions=pending_revisions,
    )


def _apply_database_migration(
    connection: Connection,
    *,
    request: MigrationApplyRequest | None = None,
    config_path: Path,
) -> MigrationApplyResult:
    request = request or MigrationApplyRequest(confirm_quiesced=True)
    _require_provisioning_authority(connection)
    _acquire_migration_lock(connection)
    plan = _plan_database_migration(connection, config_path=config_path, authority_checked=True)
    if plan.is_current:
        return MigrationApplyResult(
            previous_revision=plan.current_revision,
            applied_revisions=(),
            current_revision=plan.current_revision,
        )

    upgrade_database_to_head(connection, config_path)
    normalize_migration_version_permissions(connection)
    post_state = inspect_database_migration_state(connection, config_path)
    if post_state.status is not MigrationHeadStatus.CURRENT:
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            "Migration upgrade did not record the repository head",
        )
    target_issues = _current_database_target_issues(connection)
    if target_issues:
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            f"Post-migration current target verification failed: {list(target_issues)!r}",
        )
    _assert_version_table_contract(connection, target_revision=plan.target_head)
    return MigrationApplyResult(
        previous_revision=plan.current_revision,
        applied_revisions=plan.pending_revisions,
        current_revision=plan.target_head,
    )


def _repair_current_database_artifacts(
    connection: Connection,
    *,
    config_path: Path,
) -> ArtifactRepairResult:
    _require_provisioning_authority(connection)
    _acquire_migration_lock(connection)
    state = inspect_database_migration_state(connection, config_path)
    if state.status is not MigrationHeadStatus.CURRENT:
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            "Current database artifact repair requires the database to be at the repository head first. "
            "Run `task db:upgrade -- plan`, then `task db:upgrade -- apply --confirm-quiesced`.",
        )

    install_current_database_artifacts(connection)
    normalize_migration_version_permissions(connection)
    target_issues = _current_database_target_issues(connection)
    if target_issues:
        raise AppException(
            DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            f"Current database artifact repair verification failed: {list(target_issues)!r}",
        )
    _assert_version_table_contract(connection, target_revision=state.expected_head)
    return ArtifactRepairResult(current_revision=state.expected_head)

"""Read-only startup prerequisite probes for operator diagnosis."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import DatabaseErrorCode, MediaErrorCode, ProviderErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.database import models
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.migrations import check_runtime_database_migration_head
from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager
from filomesa.infrastructure.database.runtime_database_permissions import (
    check_runtime_database_permissions_for_manager,
)
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadinessStatus,
    check_runtime_write_epoch_readiness_for_manager,
)
from filomesa.infrastructure.server.startup_database_readiness import get_database_installation_startup_failure
from filomesa.infrastructure.server.startup_provider_diagnostics import validate_provider_config
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailureKind,
    StartupFailureReport,
    StartupMessageKey,
    StartupSafeDetail,
    build_expected_startup_report,
    build_unexpected_startup_report,
    default_startup_actions,
    report_from_exception,
)


class StartupDiagnosticProbe(Protocol):
    """The intentionally narrow, mutation-free probe surface."""

    async def check_runtime_settings(self) -> StartupFailureReport | None: ...  # pragma: no cover

    async def check_runtime_database(self) -> StartupFailureReport | None: ...  # pragma: no cover

    async def check_database_contract(self) -> StartupFailureReport | None: ...  # pragma: no cover

    async def check_storage(self) -> StartupFailureReport | None: ...  # pragma: no cover

    async def check_provider_configuration(self) -> StartupFailureReport | None: ...  # pragma: no cover

    async def check_recovery_wiring(self) -> StartupFailureReport | None: ...  # pragma: no cover


_PROBE_NAMES = (
    "check_runtime_settings",
    "check_runtime_database",
    "check_database_contract",
    "check_storage",
    "check_provider_configuration",
    "check_recovery_wiring",
)

type SettingsLoader = Callable[[str], Awaitable[Settings]]
type RecoveryWiringChecker = Callable[[], bool]


async def collect_startup_diagnostics(probes: StartupDiagnosticProbe) -> tuple[StartupFailureReport, ...]:
    """Run every read-only probe in contract order and return its failures."""
    reports: list[StartupFailureReport] = []
    for name in _PROBE_NAMES:
        report = await getattr(probes, name)()
        if report is not None:
            reports.append(report)
    return tuple(reports)


class ReadOnlyStartupProbes:
    """Probe runtime prerequisites without invoking startup bootstrap or mutations."""

    def __init__(
        self,
        database_url: str,
        settings_loader: SettingsLoader,
        recovery_wiring_checker: RecoveryWiringChecker,
    ) -> None:
        self._database_url = database_url
        self._settings_loader = settings_loader
        self._recovery_wiring_checker = recovery_wiring_checker
        self._db_manager = DatabaseManager(database_url)
        self._settings: Settings | None = None

    async def close(self) -> None:
        """Release the probe connection without changing database state."""
        await self._db_manager.close()

    async def check_runtime_settings(self) -> StartupFailureReport | None:
        try:
            self._settings = await self._settings_loader(self._database_url)
        except Exception as error:
            return build_unexpected_startup_report(
                error,
                kind=StartupFailureKind.CONFIGURATION,
                check_id=StartupCheckId.CONFIGURATION,
                details=(StartupSafeDetail(key=StartupDetailKey.ENVIRONMENT_CLASS, value="runtime"),),
            )

    async def check_runtime_database(self) -> StartupFailureReport | None:
        try:
            if not await self._db_manager_check_connection():
                return build_expected_startup_report(
                    kind=StartupFailureKind.DATABASE_CONNECTION,
                    error_code=DatabaseErrorCode.CONNECTION_ERROR,
                    message_key=StartupMessageKey.DATABASE_CONNECTION,
                    check_id=StartupCheckId.DATABASE_CONNECTION,
                    details=(StartupSafeDetail(key=StartupDetailKey.DATABASE_ROLE, value="runtime"),),
                    actions=default_startup_actions(StartupFailureKind.DATABASE_CONNECTION),
                )
        except Exception as error:
            return build_unexpected_startup_report(
                error,
                kind=StartupFailureKind.DATABASE_CONNECTION,
                check_id=StartupCheckId.DATABASE_CONNECTION,
                details=(StartupSafeDetail(key=StartupDetailKey.DATABASE_ROLE, value="runtime"),),
            )

    async def check_database_contract(self) -> StartupFailureReport | None:
        if self._settings is None:
            return None
        try:
            migration = await check_runtime_database_migration_head(self._db_manager)
        except Exception as error:
            return report_from_exception(
                error,
                kind=StartupFailureKind.DATABASE_MIGRATION,
                check_id=StartupCheckId.DATABASE_MIGRATION,
            )
        if not migration.is_current:
            return build_expected_startup_report(
                kind=StartupFailureKind.DATABASE_MIGRATION,
                error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                message_key=StartupMessageKey.DATABASE_MIGRATION,
                check_id=StartupCheckId.DATABASE_MIGRATION,
                details=(
                    StartupSafeDetail(key=StartupDetailKey.MIGRATION_STATUS, value=migration.status.value),
                    StartupSafeDetail(key=StartupDetailKey.EXPECTED_REVISION, value=migration.expected_head),
                    StartupSafeDetail(
                        key=StartupDetailKey.ACTUAL_REVISION,
                        value=",".join(migration.current_revisions) or "none",
                    ),
                ),
                actions=default_startup_actions(StartupFailureKind.DATABASE_MIGRATION),
            )
        try:
            provisioning = create_database_provisioning_manager(self._db_manager, self._settings)
            drift = await provisioning.check_schema()
        except Exception as error:
            return report_from_exception(
                error,
                kind=StartupFailureKind.DATABASE_SCHEMA,
                check_id=StartupCheckId.DATABASE_SCHEMA,
            )
        if drift.has_drift:
            return build_expected_startup_report(
                kind=StartupFailureKind.DATABASE_SCHEMA,
                error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                message_key=StartupMessageKey.DATABASE_SCHEMA,
                check_id=StartupCheckId.DATABASE_SCHEMA,
                details=(StartupSafeDetail(key=StartupDetailKey.ARTIFACT_CATEGORY, value="metadata"),),
                actions=default_startup_actions(StartupFailureKind.DATABASE_SCHEMA),
            )
        if (installation_failure := await get_database_installation_startup_failure(provisioning)) is not None:
            return installation_failure[0]
        try:
            permissions = await check_runtime_database_permissions_for_manager(self._db_manager)
        except Exception as error:
            return report_from_exception(
                error,
                kind=StartupFailureKind.DATABASE_PERMISSION,
                check_id=StartupCheckId.DATABASE_PERMISSION,
                details=(StartupSafeDetail(key=StartupDetailKey.DATABASE_ROLE, value="runtime"),),
            )
        if not permissions.is_ready:
            return build_expected_startup_report(
                kind=StartupFailureKind.DATABASE_PERMISSION,
                error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                message_key=StartupMessageKey.DATABASE_PERMISSION,
                check_id=StartupCheckId.DATABASE_PERMISSION,
                details=(StartupSafeDetail(key=StartupDetailKey.DATABASE_ROLE, value="runtime"),),
                actions=default_startup_actions(StartupFailureKind.DATABASE_PERMISSION),
            )
        try:
            readiness = await check_runtime_write_epoch_readiness_for_manager(
                self._db_manager,
                epoch_token=self._settings.runtime_write.epoch_token,
            )
        except Exception as error:
            return report_from_exception(
                error,
                kind=StartupFailureKind.RUNTIME_WRITE_EPOCH,
                check_id=StartupCheckId.RUNTIME_WRITE_EPOCH,
            )
        if readiness.status is not RuntimeWriteEpochReadinessStatus.MATCH:
            return build_expected_startup_report(
                kind=StartupFailureKind.RUNTIME_WRITE_EPOCH,
                error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                message_key=StartupMessageKey.RUNTIME_WRITE_EPOCH,
                check_id=StartupCheckId.RUNTIME_WRITE_EPOCH,
                details=(StartupSafeDetail(key=StartupDetailKey.RUNTIME_WRITE_STATUS, value=readiness.status.value),),
                actions=default_startup_actions(StartupFailureKind.RUNTIME_WRITE_EPOCH),
            )
        return None

    async def check_storage(self) -> StartupFailureReport | None:
        if self._settings is None:
            return None
        try:
            from filomesa.infrastructure.storage.s3 import S3StorageService

            if await S3StorageService(self._settings.storage).check_health():
                return None
            return build_expected_startup_report(
                kind=StartupFailureKind.STORAGE,
                error_code=MediaErrorCode.STORAGE_ERROR,
                message_key=StartupMessageKey.STORAGE,
                check_id=StartupCheckId.STORAGE,
                details=(StartupSafeDetail(key=StartupDetailKey.SERVICE, value="object_storage"),),
                actions=default_startup_actions(StartupFailureKind.STORAGE),
            )
        except Exception as error:
            return build_unexpected_startup_report(
                error,
                kind=StartupFailureKind.STORAGE,
                check_id=StartupCheckId.STORAGE,
                details=(StartupSafeDetail(key=StartupDetailKey.SERVICE, value="object_storage"),),
            )

    async def check_provider_configuration(self) -> StartupFailureReport | None:
        try:
            async with AsyncSession(self._db_manager.engine) as session:
                result = await session.execute(select(models.ProviderConfig))
                provider_configs = list(result.scalars().all())
        except Exception as error:
            return build_unexpected_startup_report(
                error,
                kind=StartupFailureKind.PROVIDER_CONFIGURATION,
                check_id=StartupCheckId.PROVIDER_CONFIGURATION,
                details=(StartupSafeDetail(key=StartupDetailKey.SERVICE, value="provider_configuration"),),
            )
        try:
            for config in provider_configs:
                validate_provider_config(config)
        except ValueError:
            return build_expected_startup_report(
                kind=StartupFailureKind.PROVIDER_CONFIGURATION,
                error_code=ServerErrorCode.CONFIGURATION_ERROR,
                message_key=StartupMessageKey.PROVIDER_CONFIGURATION,
                check_id=StartupCheckId.PROVIDER_CONFIGURATION,
                actions=default_startup_actions(StartupFailureKind.PROVIDER_CONFIGURATION),
            )
        if not any(config.is_active for config in provider_configs):
            return build_expected_startup_report(
                kind=StartupFailureKind.PROVIDER_ACTIVE,
                error_code=ProviderErrorCode.NO_ACTIVE_PROVIDER,
                message_key=StartupMessageKey.PROVIDER_ACTIVE,
                check_id=StartupCheckId.PROVIDER_ACTIVE,
                actions=default_startup_actions(StartupFailureKind.PROVIDER_ACTIVE),
            )
        return None

    async def check_recovery_wiring(self) -> StartupFailureReport | None:
        """Verify recovery composition without running the recovery sweep."""
        try:
            if self._recovery_wiring_checker():
                return None
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "recovery wiring is not callable")
        except Exception as error:
            return build_unexpected_startup_report(
                error,
                kind=StartupFailureKind.RECOVERY,
                check_id=StartupCheckId.RECOVERY,
                details=(StartupSafeDetail(key=StartupDetailKey.SERVICE, value="mandatory_recovery"),),
            )

    async def _db_manager_check_connection(self) -> bool:
        from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager

        if self._settings is None:
            async with self._db_manager.engine.connect() as connection:
                await connection.execute(select(1))
            return True
        return await create_database_provisioning_manager(self._db_manager, self._settings).check_database_connection()


__all__ = ["ReadOnlyStartupProbes", "StartupDiagnosticProbe", "collect_startup_diagnostics"]

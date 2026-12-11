"""Runtime write epoch startup preflight."""

from __future__ import annotations

import asyncio

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadinessStatus,
    check_runtime_write_epoch_readiness_for_manager,
)
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailureKind,
    StartupFailureReport,
    StartupMessageKey,
    StartupSafeDetail,
    build_expected_startup_report,
    default_startup_actions,
    report_from_exception,
)


def check_runtime_write_epoch_readiness(settings: Settings) -> StartupFailureReport | None:
    """Run the runtime write epoch gate before uvicorn can emit a lifespan traceback."""

    async def _check() -> StartupFailureReport | None:
        db_manager = DatabaseManager(settings.database.url)
        try:
            try:
                readiness = await check_runtime_write_epoch_readiness_for_manager(
                    db_manager,
                    epoch_token=settings.runtime_write.epoch_token,
                )
            except Exception as error:
                return report_from_exception(
                    error,
                    kind=StartupFailureKind.RUNTIME_WRITE_EPOCH,
                    check_id=StartupCheckId.RUNTIME_WRITE_EPOCH,
                    details=(
                        StartupSafeDetail(
                            key=StartupDetailKey.RUNTIME_WRITE_STATUS,
                            value="unavailable",
                        ),
                    ),
                )
            if readiness.status is not RuntimeWriteEpochReadinessStatus.MATCH:
                return build_expected_startup_report(
                    kind=StartupFailureKind.RUNTIME_WRITE_EPOCH,
                    error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
                    message_key=StartupMessageKey.RUNTIME_WRITE_EPOCH,
                    check_id=StartupCheckId.RUNTIME_WRITE_EPOCH,
                    details=(
                        StartupSafeDetail(
                            key=StartupDetailKey.RUNTIME_WRITE_STATUS,
                            value=readiness.status.value,
                        ),
                    ),
                    actions=default_startup_actions(StartupFailureKind.RUNTIME_WRITE_EPOCH),
                )
            return None
        finally:
            await db_manager.close()

    return asyncio.run(_check())

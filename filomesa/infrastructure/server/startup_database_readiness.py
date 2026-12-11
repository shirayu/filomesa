"""Startup database prerequisite mapping."""

from __future__ import annotations

from typing import Any

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.installation import InstallationStatus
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


def _detail(key: StartupDetailKey, value: object) -> StartupSafeDetail:
    return StartupSafeDetail(key=key, value=str(value))


async def get_database_startup_failure(manager: Any) -> tuple[StartupFailureReport, str | None] | None:
    """Map connection and installation admission without using admin existence as setup state."""
    connection_failure = await get_database_connection_startup_failure(manager)
    if connection_failure is not None:
        return connection_failure
    return await get_database_installation_startup_failure(manager)


async def get_database_connection_startup_failure(manager: Any) -> tuple[StartupFailureReport, str | None] | None:
    """Map the database connection prerequisite without querying application tables."""
    if not await manager.check_database_connection():
        report = build_expected_startup_report(
            kind=StartupFailureKind.DATABASE_CONNECTION,
            error_code=DatabaseErrorCode.CONNECTION_ERROR,
            message_key=StartupMessageKey.DATABASE_CONNECTION,
            check_id=StartupCheckId.DATABASE_CONNECTION,
            details=(_detail(StartupDetailKey.DATABASE_ROLE, "runtime"),),
            actions=default_startup_actions(StartupFailureKind.DATABASE_CONNECTION),
        )
        return report, "Database connection is not available."

    return None


async def get_database_installation_startup_failure(
    manager: Any,
) -> tuple[StartupFailureReport, str | None] | None:
    """Require one valid, completed installation row for normal runtime admission."""
    try:
        state = await manager.check_installation_state()
    except AppException as error:
        return report_from_exception(
            error,
            kind=StartupFailureKind.DATABASE_INSTALLATION,
            check_id=StartupCheckId.DATABASE_INSTALLATION,
        ), None
    except Exception as error:
        return build_unexpected_startup_report(
            error,
            kind=StartupFailureKind.DATABASE_INSTALLATION,
            check_id=StartupCheckId.DATABASE_INSTALLATION,
            details=(_detail(StartupDetailKey.SERVICE, "installation_state"),),
        ), None

    if state is None:
        status = "missing"
    else:
        status = state.status.value
    if state is not None and state.status is InstallationStatus.COMPLETED:
        return None

    report = build_expected_startup_report(
        kind=StartupFailureKind.DATABASE_INSTALLATION,
        error_code=DatabaseErrorCode.INSTALLATION_INCOMPLETE,
        message_key=StartupMessageKey.DATABASE_INSTALLATION,
        check_id=StartupCheckId.DATABASE_INSTALLATION,
        details=(_detail(StartupDetailKey.INSTALLATION_STATUS, status),),
        actions=default_startup_actions(StartupFailureKind.DATABASE_INSTALLATION),
    )
    return report, "Database installation is not complete; finish setup before starting the normal server."

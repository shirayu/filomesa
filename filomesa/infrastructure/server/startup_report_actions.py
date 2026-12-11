"""Default remediation action catalog for startup failure kinds."""

from __future__ import annotations

from typing import Any

from filomesa.infrastructure.server.startup_report_contract import (
    StartupActionCondition,
    StartupFailureKind,
    StartupRemediationAction,
)

type StepSpec = StartupRemediationAction | tuple[StartupRemediationAction, tuple[StartupActionCondition, ...]]


def default_startup_actions(kind: StartupFailureKind) -> tuple[Any, ...]:
    action_map: dict[StartupFailureKind, tuple[Any, ...]] = {
        StartupFailureKind.CONFIGURATION: _steps(
            StartupRemediationAction.CHECK_CONFIGURATION,
            StartupRemediationAction.RETRY_STARTUP,
        ),
        StartupFailureKind.COOKIE_SECURITY: _steps(
            StartupRemediationAction.FIX_COOKIE_SECURITY,
            (StartupRemediationAction.RETRY_STARTUP, (StartupActionCondition.LOCAL_DEVELOPMENT_ONLY,)),
        ),
        StartupFailureKind.DATABASE_CONNECTION: _steps(StartupRemediationAction.VERIFY_RUNTIME_DATABASE),
        StartupFailureKind.DATABASE_INSTALLATION: _steps(
            StartupRemediationAction.RUN_DATABASE_CHECKS,
            StartupRemediationAction.RETRY_STARTUP,
        ),
        StartupFailureKind.DATABASE_MIGRATION: _steps(
            StartupRemediationAction.PLAN_DATABASE_UPGRADE,
            StartupRemediationAction.STOP_APPLICATION_WRITERS,
            (
                StartupRemediationAction.APPLY_DATABASE_UPGRADE,
                (
                    StartupActionCondition.PROVISIONING_AUTHORITY_REQUIRED,
                    StartupActionCondition.WRITERS_QUIESCED_REQUIRED,
                ),
            ),
            StartupRemediationAction.RUN_DATABASE_CHECKS,
        ),
        StartupFailureKind.DATABASE_SCHEMA: _steps(
            StartupRemediationAction.VERIFY_DATABASE_RELEASE,
            StartupRemediationAction.RUN_DATABASE_CHECKS,
        ),
        StartupFailureKind.DATABASE_PERMISSION: _steps(
            (
                StartupRemediationAction.REPAIR_DATABASE_ARTIFACTS,
                (
                    StartupActionCondition.PROVISIONING_AUTHORITY_REQUIRED,
                    StartupActionCondition.WRITERS_QUIESCED_REQUIRED,
                ),
            ),
            StartupRemediationAction.RUN_DATABASE_CHECKS,
        ),
        StartupFailureKind.RUNTIME_WRITE_EPOCH: _steps(
            StartupRemediationAction.RUN_RUNTIME_WRITE_CHECK,
            (StartupRemediationAction.RUN_ORDERED_CUTOVER, (StartupActionCondition.PRODUCTION_ONLY,)),
            (
                StartupRemediationAction.RECREATE_DISPOSABLE_DATABASE,
                (
                    StartupActionCondition.LOCAL_DEVELOPMENT_ONLY,
                    StartupActionCondition.DISPOSABLE_DATABASE_ONLY,
                ),
            ),
        ),
        StartupFailureKind.STORAGE: _steps(
            StartupRemediationAction.CHECK_STORAGE_CONFIGURATION,
            StartupRemediationAction.RETRY_STARTUP,
        ),
        StartupFailureKind.PROVIDER_CONFIGURATION: _steps(
            StartupRemediationAction.CHECK_PROVIDER_CONFIGURATION,
            StartupRemediationAction.RETRY_STARTUP,
        ),
        StartupFailureKind.PROVIDER_ACTIVE: _steps(StartupRemediationAction.CHECK_PROVIDER_CONFIGURATION),
        StartupFailureKind.RECOVERY: _steps(
            StartupRemediationAction.CHECK_RECOVERY_CONFIGURATION,
            StartupRemediationAction.RETRY_STARTUP,
        ),
        StartupFailureKind.BIND: _steps(
            StartupRemediationAction.CHANGE_BIND_ADDRESS,
            StartupRemediationAction.RETRY_STARTUP,
        ),
        StartupFailureKind.CATALOG_RESTORE: _steps(StartupRemediationAction.INSPECT_DIAGNOSTIC),
        StartupFailureKind.MAINTENANCE: _steps(StartupRemediationAction.CHECK_CONFIGURATION),
        StartupFailureKind.CLEANUP: _steps(StartupRemediationAction.INSPECT_DIAGNOSTIC),
        StartupFailureKind.LIFECYCLE: _steps(StartupRemediationAction.INSPECT_DIAGNOSTIC),
        StartupFailureKind.INTERNAL: _steps(StartupRemediationAction.INSPECT_DIAGNOSTIC),
    }
    return action_map[kind]


def _steps(*values: StepSpec) -> tuple[Any, ...]:
    from filomesa.infrastructure.server.startup_report import StartupRemediationStep

    steps: list[StartupRemediationStep] = []
    for value in values:
        if isinstance(value, StartupRemediationAction):
            steps.append(StartupRemediationStep(action=value))
        else:
            action, conditions = value
            steps.append(StartupRemediationStep(action=action, conditions=conditions))
    return tuple(steps)

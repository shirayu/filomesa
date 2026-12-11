"""Runtime write startup preflight contracts."""

from __future__ import annotations

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadiness,
    RuntimeWriteEpochReadinessStatus,
)
from filomesa.presentation.cli.runtime_write_preflight import check_runtime_write_epoch_readiness
from tests.unit.presentation.cli.start_command_helpers import make_settings


class _DatabaseManager:
    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


@pytest.mark.parametrize("status", list(RuntimeWriteEpochReadinessStatus))
def test_preflight_returns_match_and_closes_manager_for_all_readiness_results(
    monkeypatch: pytest.MonkeyPatch,
    status: RuntimeWriteEpochReadinessStatus,
) -> None:
    import filomesa.presentation.cli.runtime_write_preflight as preflight

    manager = _DatabaseManager()

    async def check(*args: object, **kwargs: object) -> RuntimeWriteEpochReadiness:
        return RuntimeWriteEpochReadiness(
            status=status,
            active_epoch_id=None,
            release_identity=None,
            release_generation=None,
        )

    def make_manager(url: str) -> _DatabaseManager:
        return manager

    monkeypatch.setattr(preflight, "DatabaseManager", make_manager)
    monkeypatch.setattr(preflight, "check_runtime_write_epoch_readiness_for_manager", check)

    result = check_runtime_write_epoch_readiness(make_settings())

    assert manager.closed
    if status is RuntimeWriteEpochReadinessStatus.MATCH:
        assert result is None
    else:
        assert result is not None
        assert result.kind.value == "runtime_write_epoch"
        assert result.origin.value == "expected"
        assert result.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED
        assert tuple((detail.key.value, detail.value) for detail in result.details) == (
            ("runtime_write_status", status.value),
        )
        assert tuple(step.action.value for step in result.actions) == (
            "run_runtime_write_check",
            "run_ordered_cutover",
            "recreate_disposable_database",
        )
        assert tuple(tuple(condition.value for condition in step.conditions) for step in result.actions) == (
            (),
            ("production_only",),
            ("local_development_only", "disposable_database_only"),
        )


def test_preflight_reports_app_exception_and_closes_manager(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.presentation.cli.runtime_write_preflight as preflight

    manager = _DatabaseManager()

    async def check(*args: object, **kwargs: object) -> RuntimeWriteEpochReadiness:
        raise AppException(
            DatabaseErrorCode.QUERY_ERROR,
            "SELECT secret_value FROM system_config at postgresql+asyncpg://runtime-user:runtime-secret",
        )

    def make_manager(url: str) -> _DatabaseManager:
        return manager

    monkeypatch.setattr(preflight, "DatabaseManager", make_manager)
    monkeypatch.setattr(preflight, "check_runtime_write_epoch_readiness_for_manager", check)

    report = check_runtime_write_epoch_readiness(make_settings())

    assert report is not None
    assert report.kind.value == "runtime_write_epoch"
    assert report.origin.value == "expected"
    assert report.error_code is DatabaseErrorCode.QUERY_ERROR
    assert tuple((detail.key.value, detail.value) for detail in report.details) == (
        ("runtime_write_status", "unavailable"),
    )
    assert report.diagnostic_id is None
    assert report.exception_type is None
    assert manager.closed

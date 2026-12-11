"""Tests for maintenance job use case contracts."""

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
)


def test_maintenance_job_context_contains_only_usecase_safe_fields() -> None:
    """Maintenance context rejects scheduler and infrastructure concerns."""
    context = MaintenanceJobContext(
        started_at=datetime(2026, 6, 26, tzinfo=UTC),
        maintenance_run_token="cleanup-old-sessions:1",
    )

    assert context.started_at == datetime(2026, 6, 26, tzinfo=UTC)
    assert context.maintenance_run_token == "cleanup-old-sessions:1"

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        MaintenanceJobContext.model_validate(
            {
                "started_at": datetime(2026, 6, 26, tzinfo=UTC),
                "maintenance_run_token": "cleanup-old-sessions:2",
                "deadline": datetime(2026, 6, 26, 1, tzinfo=UTC),
            }
        )


def test_maintenance_job_result_status_vocab_and_counters() -> None:
    """Maintenance result status vocabulary is fixed."""
    assert [status.value for status in MaintenanceJobStatus] == [
        "success",
        "skipped",
        "failed",
        "cancelled",
    ]

    result = MaintenanceJobResult(
        status=MaintenanceJobStatus.SUCCESS,
        processed_count=3,
        error_count=1,
        message="partial cleanup completed",
    )

    assert result.status is MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 3
    assert result.error_count == 1
    assert result.message == "partial cleanup completed"


def test_maintenance_job_result_rejects_negative_counters() -> None:
    """Result counters are never negative."""
    with pytest.raises(ValidationError):
        MaintenanceJobResult(status=MaintenanceJobStatus.SUCCESS, processed_count=-1)

    with pytest.raises(ValidationError):
        MaintenanceJobResult(status=MaintenanceJobStatus.SUCCESS, error_count=-1)

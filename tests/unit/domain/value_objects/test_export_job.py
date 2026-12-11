"""Closed export-job status behavior."""

import pytest

from filomesa.domain.value_objects.export_job import ExportJobStatus


@pytest.mark.parametrize(
    "status",
    [ExportJobStatus.PENDING, ExportJobStatus.RUNNING, ExportJobStatus.CANCEL_REQUESTED],
)
def test_active_export_job_statuses_are_observable_by_the_runner(status: ExportJobStatus) -> None:
    assert status.is_active


@pytest.mark.parametrize(
    "status",
    [ExportJobStatus.CANCELLED, ExportJobStatus.DONE, ExportJobStatus.FAILED],
)
def test_terminal_export_job_statuses_cannot_be_observed_as_active(status: ExportJobStatus) -> None:
    assert not status.is_active
    assert status.is_terminal

"""Tests for maintenance runtime settings helpers."""

import pytest
from starlette.datastructures import State

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.infrastructure.server.maintenance_runtime import apply_maintenance_runtime_settings


def test_apply_maintenance_runtime_settings_requires_initialized_settings() -> None:
    with pytest.raises(AppException) as exc_info:
        apply_maintenance_runtime_settings(State(), MaintenanceExecutionSettings())

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR

"""Runtime application helpers for database-owned maintenance settings."""

from starlette.datastructures import State

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.infrastructure.config.maintenance import MaintenanceSettings
from filomesa.infrastructure.config.settings import Settings

_EXECUTION_JOB_NAMES = (
    "cleanup_old_sessions",
    "cleanup_expired_pending_media",
    "scan_media_integrity",
    "cleanup_orphaned_media",
    "cleanup_expired_temporary_assets",
    "cleanup_expired_browser_check_users",
    "cleanup_expired_runtime_records",
)


def apply_maintenance_runtime_settings(state: State, execution: MaintenanceExecutionSettings) -> Settings:
    """Replace the request-visible maintenance execution snapshot after persistence.

    Scheduler controls remain from the process-start environment settings. The
    combined runtime model is validated before app state is mutated so an
    execution value incompatible with an environment-owned scheduler timeout
    leaves the currently active settings untouched.
    """
    current_settings = getattr(state, "settings", None)
    if not isinstance(current_settings, Settings):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "maintenance runtime settings are not initialized")

    maintenance_payload = current_settings.maintenance.model_dump()
    execution_payload = execution.model_dump()
    for job_name in _EXECUTION_JOB_NAMES:
        maintenance_payload[job_name] = {
            **maintenance_payload[job_name],
            **execution_payload[job_name],
        }

    next_maintenance = MaintenanceSettings.model_validate(maintenance_payload)

    next_settings = current_settings.model_copy(
        update={
            "maintenance": next_maintenance,
            "maintenance_execution": execution,
        }
    )
    state.settings = next_settings
    return next_settings

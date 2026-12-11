"""Maintenance adapter for expired browser-check user recovery."""

from collections.abc import Callable

from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
    MaintenanceJobSummary,
)
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.usecase.user_expiration import (
    CleanupExpiredBrowserCheckUsersUseCase,
    CleanupExpiredBrowserCheckUsersUseCaseRequest,
)


class CleanupExpiredBrowserCheckUsersJob:
    """Run reserved-user cleanup with fresh transactions for each candidate."""

    def __init__(
        self,
        *,
        usecase_factory: Callable[[], CleanupExpiredBrowserCheckUsersUseCase],
        execution_settings_factory: Callable[[], MaintenanceExecutionSettings],
    ) -> None:
        self._usecase_factory = usecase_factory
        self._execution_settings_factory = execution_settings_factory

    @property
    def name(self) -> str:
        """Return the stable scheduler job name."""
        return "cleanup_expired_browser_check_users"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        """Run one cleanup batch and expose structured counts."""
        execution = self._execution_settings_factory().cleanup_expired_browser_check_users
        result = await self._usecase_factory().execute(
            CleanupExpiredBrowserCheckUsersUseCaseRequest(batch_size=execution.batch_size)
        )
        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=result.deleted_count,
            error_count=result.error_count,
            summary=MaintenanceJobSummary(
                deleted_count=result.deleted_count,
                failed_count=result.error_count,
                claimed_count=result.processed_count,
            ),
        )

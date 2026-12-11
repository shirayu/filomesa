"""Maintenance job for deleting stale chat sessions."""

from collections.abc import Callable
from datetime import timedelta

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.maintenance import (
    MaintenanceJobContext,
    MaintenanceJobResult,
    MaintenanceJobStatus,
)
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.usecase.chat.delete_chat_session import DeleteChatSessionUseCase, DeleteChatSessionUseCaseRequest
from filomesa.usecase.common.persisted_mutation_command_execution import execute_internal_item_outcome_policy
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationCallerOutcomeStatus,
    PersistedMutationExecutionContext,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from filomesa.usecase.maintenance.uow_factory import MaintenanceUnitOfWorkFactory

MAINTENANCE_DELETE_SESSION_EXECUTION = PersistedMutationExecutionContext(
    mutation_id=PersistedMutationId.MAINTENANCE_DELETE_SESSION,
    caller_kind=PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS,
    persisted_step_kind=PersistedMutationStepKind.MAINTENANCE_SESSION_DELETE_CALLER,
    evidence_source=PersistedMutationRevisionBatonSource.NONE,
)


class CleanupOldSessionsJob:
    """Delete stale chat sessions through DeleteChatSessionUseCase."""

    def __init__(
        self,
        *,
        uow_factory: MaintenanceUnitOfWorkFactory,
        storage: MediaStorageInterface,
        delete_session_usecase_factory: Callable[[UnitOfWorkInterface], DeleteChatSessionUseCase] | None = None,
        execution_settings_factory: Callable[[], MaintenanceExecutionSettings],
    ) -> None:
        self._uow_factory = uow_factory
        self._storage = storage
        self._delete_session_usecase_factory = delete_session_usecase_factory
        self._execution_settings_factory = execution_settings_factory

    @property
    def name(self) -> str:
        """Stable scheduler job name."""
        return "cleanup_old_sessions"

    async def run(self, context: MaintenanceJobContext) -> MaintenanceJobResult:
        """Run one stale-session cleanup batch."""
        execution = self._execution_settings_factory().cleanup_old_sessions
        if execution.retention_days is None:
            return MaintenanceJobResult(
                status=MaintenanceJobStatus.SKIPPED,
                message="cleanup_old_sessions retention_days is not configured",
            )
        cutoff = context.started_at - timedelta(days=execution.retention_days)
        uow = self._uow_factory()
        async with uow:
            sessions = await uow.chat_session_retention_query.list_sessions_older_than(
                older_than=cutoff,
                limit=execution.batch_limit,
            )

        processed_count = 0
        error_count = 0
        for session in sessions:
            mutation_uow = self._uow_factory()

            async def delete_session(
                listed_session: ChatSession = session,
                listed_uow: UnitOfWorkInterface = mutation_uow,
            ) -> bool:
                delete_session_usecase = (
                    self._delete_session_usecase_factory(listed_uow)
                    if self._delete_session_usecase_factory is not None
                    else DeleteChatSessionUseCase(uow=listed_uow, storage=self._storage)
                )
                response = await delete_session_usecase.execute(
                    DeleteChatSessionUseCaseRequest(
                        session_id=listed_session.id,
                        user_id=listed_session.user_id,
                        expected_revision=listed_session.revision,
                        caller_kind=PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS,
                    )
                )
                return response.success

            outcome = await execute_internal_item_outcome_policy(
                MAINTENANCE_DELETE_SESSION_EXECUTION,
                session_id=session.id,
                session_revision=session.revision,
                command=delete_session,
            )
            if outcome.status != PersistedMutationCallerOutcomeStatus.ERROR:
                processed_count += 1
            if outcome.status != PersistedMutationCallerOutcomeStatus.PROCESSED:
                error_count += 1

        message = None
        if len(sessions) == execution.batch_limit:
            message = "batch limit reached; more stale sessions may remain"

        return MaintenanceJobResult(
            status=MaintenanceJobStatus.SUCCESS,
            processed_count=processed_count,
            error_count=error_count,
            message=message,
        )

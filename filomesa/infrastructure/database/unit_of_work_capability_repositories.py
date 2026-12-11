"""Capability-specific repository access for SQLAlchemy Unit of Work variants."""

from __future__ import annotations

from typing import cast

from filomesa.domain.repositories.chat_message_command import (
    ChatMessageCommandRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_command import (
    ChatSessionCommandRepositoryInterface,
)
from filomesa.domain.repositories.durable_action_recovery_repository import (
    DurableActionRecoveryQueryRepositoryInterface,
)
from filomesa.domain.repositories.durable_action_repository import (
    DurableActionQueryRepositoryInterface,
    DurableActionRepositoryInterface,
    DurableActionStopRepositoryInterface,
)
from filomesa.domain.repositories.operator_password_reset_repository import OperatorPasswordResetRepositoryInterface
from filomesa.domain.repositories.runtime_cutover_repository import (
    RuntimeCutoverCreatorRepositoryInterface,
    RuntimeCutoverRepositoryInterface,
)
from filomesa.domain.repositories.setup_claim_repository import SetupClaimIssuerRepositoryInterface
from filomesa.domain.repositories.workflow_execution_command import WorkflowExecutionCommandRepositoryInterface
from filomesa.infrastructure.database.unit_of_work_repositories import UnitOfWorkRepositoryAccessMixin


class RuntimeWriteRepositoryAccessMixin(UnitOfWorkRepositoryAccessMixin):
    """Expose protected command repositories only to epoch-bound transactions."""

    @property
    def chat_session_command(self) -> ChatSessionCommandRepositoryInterface:
        return self._repos.chat_session

    @property
    def chat_message_command(self) -> ChatMessageCommandRepositoryInterface:
        return self._repos.chat_message

    @property
    def workflow_execution_command(self) -> WorkflowExecutionCommandRepositoryInterface:
        return self._repos.workflow_execution_command

    @property
    def durable_action(self) -> DurableActionRepositoryInterface:
        return self._repos.durable_action

    @property
    def durable_action_query(self) -> DurableActionQueryRepositoryInterface:
        return self._repos.durable_action

    @property
    def durable_action_stop(self) -> DurableActionStopRepositoryInterface:
        return self._repos.durable_action

    @property
    def durable_action_recovery(self) -> DurableActionRecoveryQueryRepositoryInterface:
        return cast(DurableActionRecoveryQueryRepositoryInterface, self._repos.durable_action)


class OperatorRepositoryAccessMixin(UnitOfWorkRepositoryAccessMixin):
    """Expose control-plane repositories only to the operator composition root."""

    @property
    def runtime_cutover(self) -> RuntimeCutoverRepositoryInterface:
        return self._repos.runtime_cutover

    @property
    def runtime_cutover_creator(self) -> RuntimeCutoverCreatorRepositoryInterface:
        return self._repos.runtime_cutover

    @property
    def operator_password_reset(self) -> OperatorPasswordResetRepositoryInterface:
        return self._repos.operator_password_reset

    @property
    def setup_claim_issuer(self) -> SetupClaimIssuerRepositoryInterface:
        return self._repos.setup_claim_issuer

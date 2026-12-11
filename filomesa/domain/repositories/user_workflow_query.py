"""User workflow query repository interface."""

from typing import Protocol, runtime_checkable

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.value_objects.identifiers import UserId, WorkflowId
from filomesa.domain.value_objects.user_workflow_list import UserWorkflowListResult


@runtime_checkable
class UserWorkflowQueryRepositoryInterface(Protocol):
    """Interface for user workflow read operations."""

    async def list_by_user_id(self, user_id: UserId) -> UserWorkflowListResult:
        """List all workflows for the user."""
        ...  # pragma: no cover

    async def get_by_id(self, user_id: UserId, workflow_id: WorkflowId) -> UserWorkflow | None:
        """Get one workflow by user scope and workflow ID."""
        ...  # pragma: no cover

    async def exists_by_id(self, user_id: UserId, workflow_id: WorkflowId) -> bool:
        """Check whether a workflow row exists regardless of payload validity."""
        ...  # pragma: no cover

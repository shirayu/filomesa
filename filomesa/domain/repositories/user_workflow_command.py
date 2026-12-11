"""User workflow command repository interface."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.value_objects.identifiers import UserId, WorkflowId


@runtime_checkable
class UserWorkflowCommandRepositoryInterface(Protocol):
    """Interface for user workflow write operations."""

    async def create(self, workflow: UserWorkflow) -> UserWorkflow:
        """Create a workflow for a user."""
        ...  # pragma: no cover

    async def update(self, workflow: UserWorkflow, expected_updated_at: datetime) -> UserWorkflow:
        """Update an existing workflow for a user."""
        ...  # pragma: no cover

    async def delete(self, user_id: UserId, workflow_id: WorkflowId, expected_updated_at: datetime) -> None:
        """Delete a workflow for a user."""
        ...  # pragma: no cover

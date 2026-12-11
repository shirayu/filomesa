"""User workflow persistence entity."""

from datetime import UTC, datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.value_objects.identifiers import UserId, WorkflowId
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition


class UserWorkflow(BaseModel):
    """Workflow definition persisted for a specific user."""

    model_config = ConfigDict(extra="forbid")

    id: WorkflowId
    user_id: UserId
    workflow: WorkflowDefinition
    enabled: bool
    created_at: datetime | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def validate_consistency(self) -> UserWorkflow:
        """Ensure duplicated columns and workflow payload stay consistent."""
        if self.workflow.id != self.id:
            raise ValueError("Workflow id mismatch")
        if self.workflow.enabled != self.enabled:
            raise ValueError("Workflow enabled mismatch")
        return self

    def set_enabled(self, enabled: bool) -> Self:
        """Update enabled state on both duplicated fields."""
        self.enabled = enabled
        self.workflow = self.workflow.model_copy(update={"enabled": enabled})
        return self

    def apply_workflow(self, workflow: WorkflowDefinition) -> Self:
        """Replace workflow payload while keeping entity-level consistency."""
        self.id = workflow.id
        self.workflow = workflow
        self.enabled = workflow.enabled
        return self

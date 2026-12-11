"""Workflow list DTOs used for tolerant read paths."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import ErrorCode, ValidationErrorCode
from filomesa.domain.value_objects.identifiers import WorkflowId


class InvalidUserWorkflow(BaseModel):
    """Stored workflow metadata for payloads that can no longer be materialized."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: WorkflowId
    enabled: bool
    error_code: ErrorCode = ValidationErrorCode.FIELD_INVALID
    reason: str
    raw_workflow_json: str
    created_at: datetime | None = None
    updated_at: datetime | None = None


class UserWorkflowListResult(BaseModel):
    """List result that preserves both valid and invalid stored workflows."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    workflows: list[UserWorkflow]
    invalid_workflows: list[InvalidUserWorkflow] = []

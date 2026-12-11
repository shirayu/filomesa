"""Workflow preset API response schemas."""

from pydantic import BaseModel

from filomesa.domain.value_objects.identifiers import WorkflowPresetId
from filomesa.domain.value_objects.workflow_definition import WorkflowPresetVersion
from filomesa.presentation.schemas.responses.workflow import UserWorkflowResponse


class WorkflowPresetSummary(BaseModel):
    preset_id: WorkflowPresetId
    version: WorkflowPresetVersion
    update_note: str
    category: str
    name: str
    description: str | None


class ListWorkflowPresetsResponse(BaseModel):
    presets: list[WorkflowPresetSummary]


class ImportWorkflowPresetResponse(BaseModel):
    workflow: UserWorkflowResponse

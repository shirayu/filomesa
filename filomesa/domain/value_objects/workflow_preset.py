"""Workflow preset value objects."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import WorkflowPresetId
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.domain.value_objects.workflow_definition_models import WorkflowPresetVersion


class WorkflowPreset(BaseModel):
    """A server-provided workflow template."""

    model_config = ConfigDict(extra="forbid")

    preset_id: WorkflowPresetId
    category: str
    version: WorkflowPresetVersion
    update_note: str = Field(min_length=1, max_length=240)
    source_fingerprint: str
    workflow: WorkflowDefinition


class WorkflowPresetCatalogMetadata(BaseModel):
    """Metadata stored beside a catalog workflow definition."""

    model_config = ConfigDict(extra="forbid")

    preset_id: WorkflowPresetId
    version: WorkflowPresetVersion
    update_note: str = Field(min_length=1, max_length=240)

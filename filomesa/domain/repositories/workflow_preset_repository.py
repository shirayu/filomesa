"""Workflow preset repository interface."""

from typing import Protocol

from filomesa.domain.value_objects.workflow_preset import WorkflowPreset, WorkflowPresetId


# lint: uow-exempt - file-system-backed preset store; no database transaction involved
class WorkflowPresetRepositoryInterface(Protocol):
    def list(self) -> list[WorkflowPreset]: ...  # pragma: no cover
    def get_by_id(self, preset_id: WorkflowPresetId) -> WorkflowPreset | None: ...  # pragma: no cover

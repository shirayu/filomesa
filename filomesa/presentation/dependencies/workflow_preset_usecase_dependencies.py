"""Dependency providers for workflow preset use cases."""

from fastapi import Depends, Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.workflow_preset_repository import WorkflowPresetRepositoryInterface
from filomesa.presentation.dependencies.infrastructure_dependencies import get_unit_of_work
from filomesa.usecase.workflow_preset import (
    ImportWorkflowPresetUseCase,
    ListWorkflowPresetsUseCase,
    UpdateWorkflowPresetUseCase,
)


def get_workflow_preset_repository(request: Request) -> WorkflowPresetRepositoryInterface:
    return request.app.state.workflow_preset_repository


async def get_list_workflow_presets_usecase(
    repo: WorkflowPresetRepositoryInterface = Depends(get_workflow_preset_repository),
) -> ListWorkflowPresetsUseCase:
    return ListWorkflowPresetsUseCase(repo)


async def get_import_workflow_preset_usecase(
    repo: WorkflowPresetRepositoryInterface = Depends(get_workflow_preset_repository),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ImportWorkflowPresetUseCase:
    return ImportWorkflowPresetUseCase(repo, uow)


async def get_update_workflow_preset_usecase(
    repo: WorkflowPresetRepositoryInterface = Depends(get_workflow_preset_repository),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateWorkflowPresetUseCase:
    return UpdateWorkflowPresetUseCase(repo, uow)

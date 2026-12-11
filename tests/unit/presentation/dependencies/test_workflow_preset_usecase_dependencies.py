"""Tests for workflow preset use case dependency providers."""

from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.workflow_preset_repository import WorkflowPresetRepositoryInterface
from filomesa.presentation.dependencies import workflow_preset_usecase_dependencies as deps
from tests.factories import make_typed_double


@pytest.mark.asyncio
async def test_get_workflow_preset_repository() -> None:
    repo = MagicMock(spec=WorkflowPresetRepositoryInterface)
    request = MagicMock()
    request.app.state.workflow_preset_repository = repo

    result = deps.get_workflow_preset_repository(request)

    assert result is repo


@pytest.mark.asyncio
async def test_get_list_workflow_presets_usecase() -> None:
    from filomesa.usecase.workflow_preset import ListWorkflowPresetsUseCase

    repo = make_typed_double(WorkflowPresetRepositoryInterface)

    result = await deps.get_list_workflow_presets_usecase(repo=repo)

    assert isinstance(result, ListWorkflowPresetsUseCase)


@pytest.mark.asyncio
async def test_get_import_workflow_preset_usecase() -> None:
    repo = make_typed_double(WorkflowPresetRepositoryInterface)
    uow = make_typed_double(UnitOfWorkInterface)

    from filomesa.usecase.workflow_preset import ImportWorkflowPresetUseCase

    result = await deps.get_import_workflow_preset_usecase(repo=repo, uow=uow)

    assert isinstance(result, ImportWorkflowPresetUseCase)


@pytest.mark.asyncio
async def test_get_update_workflow_preset_usecase() -> None:
    from filomesa.usecase.workflow_preset import UpdateWorkflowPresetUseCase

    repo = make_typed_double(WorkflowPresetRepositoryInterface)
    uow = make_typed_double(UnitOfWorkInterface)

    result = await deps.get_update_workflow_preset_usecase(repo=repo, uow=uow)

    assert isinstance(result, UpdateWorkflowPresetUseCase)
    assert result._repo is repo
    assert result._uow is uow

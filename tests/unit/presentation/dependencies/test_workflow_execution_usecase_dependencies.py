"""Tests for workflow execution history use case dependency providers."""

from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.presentation.dependencies import workflow_execution_usecase_dependencies as deps
from tests.factories import make_typed_double


@pytest.mark.asyncio
async def test_workflow_execution_usecase_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    append_uc = MagicMock(return_value=object())
    list_uc = MagicMock(return_value=object())
    monkeypatch.setattr(deps, "AppendWorkflowExecutionUseCase", append_uc)
    monkeypatch.setattr(deps, "ListWorkflowExecutionLogsUseCase", list_uc)

    uow = make_typed_double(UnitOfWorkInterface)

    assert await deps.get_append_workflow_execution_usecase(uow) is append_uc.return_value
    assert await deps.get_list_workflow_execution_logs_usecase(uow) is list_uc.return_value

    append_uc.assert_called_once_with(uow)
    list_uc.assert_called_once_with(uow)

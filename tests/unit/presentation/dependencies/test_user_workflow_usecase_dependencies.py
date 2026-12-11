"""Tests for user workflow use case dependency providers."""

from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.presentation.dependencies import user_workflow_usecase_dependencies as deps
from tests.factories import make_typed_double


@pytest.mark.asyncio
async def test_user_workflow_usecase_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    list_uc = MagicMock(return_value=object())
    create_uc = MagicMock(return_value=object())
    update_uc = MagicMock(return_value=object())
    delete_uc = MagicMock(return_value=object())
    set_enabled_uc = MagicMock(return_value=object())
    monkeypatch.setattr(deps, "ListUserWorkflowsUseCase", list_uc)
    monkeypatch.setattr(deps, "CreateUserWorkflowUseCase", create_uc)
    monkeypatch.setattr(deps, "UpdateUserWorkflowUseCase", update_uc)
    monkeypatch.setattr(deps, "DeleteUserWorkflowUseCase", delete_uc)
    monkeypatch.setattr(deps, "SetUserWorkflowEnabledUseCase", set_enabled_uc)

    uow = make_typed_double(UnitOfWorkInterface)

    assert await deps.get_list_user_workflows_usecase(uow) is list_uc.return_value
    assert await deps.get_create_user_workflow_usecase(uow) is create_uc.return_value
    assert await deps.get_update_user_workflow_usecase(uow) is update_uc.return_value
    assert await deps.get_delete_user_workflow_usecase(uow) is delete_uc.return_value
    assert await deps.get_set_user_workflow_enabled_usecase(uow) is set_enabled_uc.return_value

    list_uc.assert_called_once_with(uow)
    create_uc.assert_called_once_with(uow)
    update_uc.assert_called_once_with(uow)
    delete_uc.assert_called_once_with(uow)
    set_enabled_uc.assert_called_once_with(uow)

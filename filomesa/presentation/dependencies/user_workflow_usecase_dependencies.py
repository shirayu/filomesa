"""Dependency providers for user workflow use cases."""

from fastapi import Depends

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.presentation.dependencies.infrastructure_dependencies import get_unit_of_work
from filomesa.usecase.workflow import (
    CreateUserWorkflowUseCase,
    DeleteUserWorkflowUseCase,
    ListUserWorkflowsUseCase,
    SetUserWorkflowEnabledUseCase,
    UpdateUserWorkflowUseCase,
)


async def get_list_user_workflows_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ListUserWorkflowsUseCase:
    """Dependency provider for ListUserWorkflowsUseCase."""
    return ListUserWorkflowsUseCase(uow)


async def get_create_user_workflow_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> CreateUserWorkflowUseCase:
    """Dependency provider for CreateUserWorkflowUseCase."""
    return CreateUserWorkflowUseCase(uow)


async def get_update_user_workflow_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> UpdateUserWorkflowUseCase:
    """Dependency provider for UpdateUserWorkflowUseCase."""
    return UpdateUserWorkflowUseCase(uow)


async def get_delete_user_workflow_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> DeleteUserWorkflowUseCase:
    """Dependency provider for DeleteUserWorkflowUseCase."""
    return DeleteUserWorkflowUseCase(uow)


async def get_set_user_workflow_enabled_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> SetUserWorkflowEnabledUseCase:
    """Dependency provider for SetUserWorkflowEnabledUseCase."""
    return SetUserWorkflowEnabledUseCase(uow)

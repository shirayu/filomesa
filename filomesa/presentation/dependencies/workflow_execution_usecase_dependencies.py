"""Dependency providers for workflow execution history use cases."""

from fastapi import Depends

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_public_runtime_write_unit_of_work,
    get_unit_of_work,
)
from filomesa.usecase.workflow_execution import (
    AppendWorkflowExecutionUseCase,
    ListWorkflowExecutionLogsUseCase,
)


async def get_append_workflow_execution_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
) -> AppendWorkflowExecutionUseCase:
    """Dependency provider for AppendWorkflowExecutionUseCase."""
    return AppendWorkflowExecutionUseCase(uow)


async def get_list_workflow_execution_logs_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ListWorkflowExecutionLogsUseCase:
    """Dependency provider for ListWorkflowExecutionLogsUseCase."""
    return ListWorkflowExecutionLogsUseCase(uow)

"""Workflow execution history API endpoints."""

import uuid

from fastapi import Depends, status

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionLogQuery,
)
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_append_workflow_execution_usecase,
    get_list_workflow_execution_logs_usecase,
)
from filomesa.presentation.mappers import build_workflow_execution_log_entry_response
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import AUTHENTICATED_ENDPOINT_RESPONSES
from filomesa.presentation.schemas.requests.workflow import (
    AppendWorkflowExecutionRequest,
    ListWorkflowExecutionLogsRequest,
)
from filomesa.presentation.schemas.responses.workflow import (
    AppendWorkflowExecutionResponse,
    ListWorkflowExecutionLogsResponse,
)
from filomesa.usecase.workflow_execution import (
    AppendWorkflowExecutionUseCase,
    AppendWorkflowExecutionUseCaseRequest,
    ListWorkflowExecutionLogsUseCase,
    ListWorkflowExecutionLogsUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


def _require_user_id(current_user: User) -> uuid.UUID:
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)
    return current_user.id


@router.get(
    APIRoute.USER_WORKFLOW_EXECUTIONS,
    response_model=ListWorkflowExecutionLogsResponse,
    responses=AUTHENTICATED_ENDPOINT_RESPONSES,
)
async def list_workflow_execution_logs(
    request: ListWorkflowExecutionLogsRequest = Depends(),
    current_user: User = Depends(get_current_user),
    usecase: ListWorkflowExecutionLogsUseCase = Depends(get_list_workflow_execution_logs_usecase),
) -> ListWorkflowExecutionLogsResponse:
    """List owner-scoped workflow execution history with child step records."""
    usecase_request = ListWorkflowExecutionLogsUseCaseRequest(
        user_id=_require_user_id(current_user),
        query=ExecutionLogQuery.model_validate(request.model_dump(exclude_none=True)),
    )
    result = await usecase.execute(usecase_request)
    return ListWorkflowExecutionLogsResponse(
        entries=[build_workflow_execution_log_entry_response(entry) for entry in result.entries],
        next_cursor=result.next_cursor,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.WORKFLOW_EXECUTION_APPEND,
    response_model=AppendWorkflowExecutionResponse,
    status_code=status.HTTP_201_CREATED,
    responses=AUTHENTICATED_ENDPOINT_RESPONSES,
)
async def append_workflow_execution(
    request: AppendWorkflowExecutionRequest,
    current_user: User = Depends(get_current_user),
    usecase: AppendWorkflowExecutionUseCase = Depends(get_append_workflow_execution_usecase),
) -> AppendWorkflowExecutionResponse:
    """Append one workflow execution history record for the current user's own session."""
    usecase_request = AppendWorkflowExecutionUseCaseRequest(
        user_id=_require_user_id(current_user),
        execution_record=request.execution_record,
        step_records=request.step_records,
    )
    result = await usecase.execute(usecase_request)
    return AppendWorkflowExecutionResponse(persisted=result.persisted)

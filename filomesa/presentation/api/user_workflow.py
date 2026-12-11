"""User workflow API endpoints."""

import uuid

from fastapi import APIRouter, Depends, status

from filomesa.domain.entities.user import User
from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import WorkflowId
from filomesa.domain.value_objects.user_workflow_list import InvalidUserWorkflow
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_create_user_workflow_usecase,
    get_delete_user_workflow_usecase,
    get_list_user_workflows_usecase,
    get_set_user_workflow_enabled_usecase,
    get_update_user_workflow_usecase,
)
from filomesa.presentation.schemas.error import AUTHENTICATED_ENDPOINT_RESPONSES, ErrorResponse
from filomesa.presentation.schemas.requests.workflow import (
    CreateUserWorkflowRequest,
    DeleteUserWorkflowRequest,
    SetUserWorkflowEnabledRequest,
    UpdateUserWorkflowRequest,
)
from filomesa.presentation.schemas.responses.workflow import (
    DeleteUserWorkflowResponse,
    InvalidUserWorkflowResponse,
    ListUserWorkflowsResponse,
    UserWorkflowResponse,
)
from filomesa.usecase.workflow import (
    CreateUserWorkflowUseCase,
    CreateUserWorkflowUseCaseRequest,
    DeleteUserWorkflowUseCase,
    DeleteUserWorkflowUseCaseRequest,
    ListUserWorkflowsUseCase,
    ListUserWorkflowsUseCaseRequest,
    SetUserWorkflowEnabledUseCase,
    SetUserWorkflowEnabledUseCaseRequest,
    UpdateUserWorkflowUseCase,
    UpdateUserWorkflowUseCaseRequest,
)

router = APIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


def _require_user_id(current_user: User) -> uuid.UUID:
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)
    return current_user.id


def _to_response(entity: UserWorkflow) -> UserWorkflowResponse:
    return UserWorkflowResponse(
        workflow=entity.workflow,
        created_at=entity.created_at,
        updated_at=entity.updated_at,
    )


def _to_invalid_response(item: InvalidUserWorkflow) -> InvalidUserWorkflowResponse:
    return InvalidUserWorkflowResponse(
        id=item.id,
        enabled=item.enabled,
        error_code=item.error_code,
        reason=item.reason,
        raw_workflow_json=item.raw_workflow_json,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.get(
    APIRoute.USER_WORKFLOWS,
    response_model=ListUserWorkflowsResponse,
    responses=AUTHENTICATED_ENDPOINT_RESPONSES,
)
async def list_user_workflows(
    current_user: User = Depends(get_current_user),
    usecase: ListUserWorkflowsUseCase = Depends(get_list_user_workflows_usecase),
) -> ListUserWorkflowsResponse:
    """List current user's workflow definitions."""
    request = ListUserWorkflowsUseCaseRequest(user_id=_require_user_id(current_user))
    result = await usecase.execute(request)
    return ListUserWorkflowsResponse(
        workflows=[_to_response(item) for item in result.workflows],
        invalid_workflows=[_to_invalid_response(item) for item in result.invalid_workflows],
    )


@router.post(
    APIRoute.USER_WORKFLOWS,
    response_model=UserWorkflowResponse,
    status_code=status.HTTP_201_CREATED,
    responses={**AUTHENTICATED_ENDPOINT_RESPONSES, 400: {"model": ErrorResponse}},
)
async def create_user_workflow(
    request: CreateUserWorkflowRequest,
    current_user: User = Depends(get_current_user),
    usecase: CreateUserWorkflowUseCase = Depends(get_create_user_workflow_usecase),
) -> UserWorkflowResponse:
    """Create a workflow for current user."""
    usecase_request = CreateUserWorkflowUseCaseRequest(
        user_id=_require_user_id(current_user),
        workflow=request.workflow,
    )
    result = await usecase.execute(usecase_request)
    return _to_response(result.workflow)


@router.put(
    APIRoute.USER_WORKFLOW_BY_ID,
    response_model=UserWorkflowResponse,
    responses={**AUTHENTICATED_ENDPOINT_RESPONSES, 400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def update_user_workflow(
    workflow_id: WorkflowId,
    request: UpdateUserWorkflowRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserWorkflowUseCase = Depends(get_update_user_workflow_usecase),
) -> UserWorkflowResponse:
    """Update an existing workflow for current user."""
    if request.workflow.id != workflow_id:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Path workflow_id and payload workflow.id must match")

    usecase_request = UpdateUserWorkflowUseCaseRequest(
        user_id=_require_user_id(current_user),
        workflow_id=workflow_id,
        workflow=request.workflow,
        expected_updated_at=request.expected_updated_at,
    )
    result = await usecase.execute(usecase_request)
    return _to_response(result.workflow)


@router.delete(
    APIRoute.USER_WORKFLOW_BY_ID,
    response_model=DeleteUserWorkflowResponse,
    responses={**AUTHENTICATED_ENDPOINT_RESPONSES, 404: {"model": ErrorResponse}},
)
async def delete_user_workflow(
    workflow_id: WorkflowId,
    request: DeleteUserWorkflowRequest,
    current_user: User = Depends(get_current_user),
    usecase: DeleteUserWorkflowUseCase = Depends(get_delete_user_workflow_usecase),
) -> DeleteUserWorkflowResponse:
    """Delete a workflow for current user."""
    usecase_request = DeleteUserWorkflowUseCaseRequest(
        user_id=_require_user_id(current_user),
        workflow_id=workflow_id,
        expected_updated_at=request.expected_updated_at,
    )
    result = await usecase.execute(usecase_request)
    return DeleteUserWorkflowResponse(success=result.success)


@router.patch(
    APIRoute.USER_WORKFLOW_ENABLED,
    response_model=UserWorkflowResponse,
    responses={**AUTHENTICATED_ENDPOINT_RESPONSES, 404: {"model": ErrorResponse}},
)
async def set_user_workflow_enabled(
    workflow_id: WorkflowId,
    request: SetUserWorkflowEnabledRequest,
    current_user: User = Depends(get_current_user),
    usecase: SetUserWorkflowEnabledUseCase = Depends(get_set_user_workflow_enabled_usecase),
) -> UserWorkflowResponse:
    """Toggle workflow enabled state for current user."""
    usecase_request = SetUserWorkflowEnabledUseCaseRequest(
        user_id=_require_user_id(current_user),
        workflow_id=workflow_id,
        enabled=request.enabled,
        expected_updated_at=request.expected_updated_at,
    )
    result = await usecase.execute(usecase_request)
    return _to_response(result.workflow)

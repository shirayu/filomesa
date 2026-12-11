"""Workflow preset API endpoints."""

from fastapi import APIRouter, Depends, status

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import WorkflowPresetId
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_import_workflow_preset_usecase,
    get_list_workflow_presets_usecase,
    get_update_workflow_preset_usecase,
)
from filomesa.presentation.schemas.error import AUTHENTICATED_ENDPOINT_RESPONSES, ErrorResponse
from filomesa.presentation.schemas.requests.workflow import UpdateWorkflowPresetRequest
from filomesa.presentation.schemas.responses.workflow import UserWorkflowResponse
from filomesa.presentation.schemas.responses.workflow_preset import (
    ImportWorkflowPresetResponse,
    ListWorkflowPresetsResponse,
    WorkflowPresetSummary,
)
from filomesa.usecase.workflow_preset import (
    ImportWorkflowPresetUseCase,
    ImportWorkflowPresetUseCaseRequest,
    ListWorkflowPresetsUseCase,
    ListWorkflowPresetsUseCaseRequest,
    UpdateWorkflowPresetUseCase,
    UpdateWorkflowPresetUseCaseRequest,
)

router = APIRouter(prefix=APIPrefix.API, tags=[APITag.WORKFLOW])


def _require_user_id(current_user: User):
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)
    return current_user.id


@router.get(
    APIRoute.WORKFLOW_PRESETS,
    response_model=ListWorkflowPresetsResponse,
    responses=AUTHENTICATED_ENDPOINT_RESPONSES,
)
async def list_workflow_presets(
    current_user: User = Depends(get_current_user),
    usecase: ListWorkflowPresetsUseCase = Depends(get_list_workflow_presets_usecase),
) -> ListWorkflowPresetsResponse:
    """List available workflow presets."""
    result = await usecase.execute(ListWorkflowPresetsUseCaseRequest())
    summaries = [
        WorkflowPresetSummary(
            preset_id=p.preset_id,
            version=p.version,
            update_note=p.update_note,
            category=p.category,
            name=p.workflow.name,
            description=p.workflow.description,
        )
        for p in result.presets
    ]
    return ListWorkflowPresetsResponse(presets=summaries)


@router.post(
    APIRoute.WORKFLOW_PRESET_IMPORT,
    response_model=ImportWorkflowPresetResponse,
    status_code=status.HTTP_201_CREATED,
    responses={**AUTHENTICATED_ENDPOINT_RESPONSES, 404: {"model": ErrorResponse}},
)
async def import_workflow_preset(
    preset_id: WorkflowPresetId,
    current_user: User = Depends(get_current_user),
    usecase: ImportWorkflowPresetUseCase = Depends(get_import_workflow_preset_usecase),
) -> ImportWorkflowPresetResponse:
    """Import a workflow preset into the current user's workflows."""
    usecase_request = ImportWorkflowPresetUseCaseRequest(
        user_id=_require_user_id(current_user),
        preset_id=preset_id,
    )
    result = await usecase.execute(usecase_request)
    return ImportWorkflowPresetResponse(
        workflow=UserWorkflowResponse(
            workflow=result.workflow.workflow,
            created_at=result.workflow.created_at,
            updated_at=result.workflow.updated_at,
        )
    )


@router.post(
    APIRoute.WORKFLOW_PRESET_UPDATE,
    response_model=ImportWorkflowPresetResponse,
    responses=AUTHENTICATED_ENDPOINT_RESPONSES,
)
async def update_workflow_preset(
    request: UpdateWorkflowPresetRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateWorkflowPresetUseCase = Depends(get_update_workflow_preset_usecase),
) -> ImportWorkflowPresetResponse:
    """Update one installed workflow from its stable preset identity."""
    result = await usecase.execute(
        UpdateWorkflowPresetUseCaseRequest(
            user_id=_require_user_id(current_user),
            preset_id=request.preset_id,
            workflow_id=request.workflow_id,
            expected_updated_at=request.expected_updated_at,
            confirmed_fingerprint=request.confirmed_fingerprint,
        )
    )
    return ImportWorkflowPresetResponse(
        workflow=UserWorkflowResponse(
            workflow=result.workflow.workflow,
            created_at=result.workflow.created_at,
            updated_at=result.workflow.updated_at,
        )
    )

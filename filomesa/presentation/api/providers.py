from fastapi import APIRouter, Depends, Query, status

from filomesa.domain.entities.provider_config import RESERVED_PROVIDER_IDS, ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_create_provider_usecase,
    get_delete_provider_usecase,
    get_list_providers_usecase,
    get_llama_swap_config_usecase,
    get_provider_status_usecase,
    get_test_provider_draft_model_usecase,
    get_update_provider_usecase,
)
from filomesa.presentation.schemas.error import ADMIN_ENDPOINT_RESPONSES, ErrorResponse
from filomesa.presentation.schemas.requests.provider import (
    CreateProviderRequest,
    ProviderDraftModelTestRequest,
    UpdateProviderRequest,
)
from filomesa.presentation.schemas.responses.provider import (
    DeleteProviderResponse,
    ListProvidersResponse,
    LlamaSwapConfigReadbackResponse,
    ProviderDraftModel,
    ProviderDraftModelTestResponse,
    ProviderResponse,
    ProviderRuntimeStatusResponse,
)
from filomesa.usecase.provider import (
    CreateProviderUseCase,
    CreateProviderUseCaseRequest,
    DeleteProviderUseCase,
    DeleteProviderUseCaseRequest,
    GetLlamaSwapConfigUseCase,
    GetLlamaSwapConfigUseCaseRequest,
    GetProviderStatusUseCase,
    GetProviderStatusUseCaseRequest,
    ListProvidersUseCase,
    ListProvidersUseCaseRequest,
    ProviderDraftModelTestUseCase,
    ProviderDraftModelTestUseCaseRequest,
    UpdateProviderUseCase,
    UpdateProviderUseCaseRequest,
)

router = APIRouter(prefix=f"{APIPrefix.API}/admin", tags=[APITag.ADMIN])
status_router = APIRouter(prefix=APIPrefix.API, tags=[APITag.ADMIN])


def _convert_provider_response(provider: ProviderConfig) -> ProviderResponse:
    return ProviderResponse(
        id=provider.id,
        name=provider.name,
        provider_type=ProviderType(provider.provider_type),
        base_url=provider.base_url,
        timeout_seconds=provider.timeout_seconds,
        model_management_url=provider.model_management_url,
        stream_first_token_timeout_seconds=provider.stream_first_token_timeout_seconds,
        stream_inter_chunk_timeout_seconds=provider.stream_inter_chunk_timeout_seconds,
        stream_model_load_timeout_seconds=provider.stream_model_load_timeout_seconds,
        is_active=provider.is_active,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
    )


def _ensure_not_reserved(provider_id: ProviderId) -> None:
    if provider_id in RESERVED_PROVIDER_IDS:
        raise AppException(ProviderErrorCode.RESERVED_PROVIDER_ID, "Provider ID is reserved")


@router.get(
    APIRoute.PROVIDERS,
    response_model=ListProvidersResponse,
    responses=ADMIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def list_providers(
    include_inactive: bool = Query(default=True),
    usecase: ListProvidersUseCase = Depends(get_list_providers_usecase),
) -> ListProvidersResponse:
    """List providers (admin only)."""
    request = ListProvidersUseCaseRequest(include_inactive=include_inactive)
    result = await usecase.execute(request)
    providers = [_convert_provider_response(provider) for provider in result.providers]
    return ListProvidersResponse(providers=providers)


@router.post(
    APIRoute.PROVIDERS,
    response_model=ProviderResponse,
    status_code=status.HTTP_201_CREATED,
    responses={**ADMIN_ENDPOINT_RESPONSES, 400: {"model": ErrorResponse}},
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def create_provider(
    request: CreateProviderRequest,
    usecase: CreateProviderUseCase = Depends(get_create_provider_usecase),
) -> ProviderResponse:
    """Create a provider (admin only)."""
    usecase_request = CreateProviderUseCaseRequest(
        id=request.id,
        name=request.name,
        provider_type=request.provider_type,
        base_url=request.base_url,
        timeout_seconds=request.timeout_seconds,
        model_management_url=request.model_management_url,
        stream_first_token_timeout_seconds=request.stream_first_token_timeout_seconds,
        stream_inter_chunk_timeout_seconds=request.stream_inter_chunk_timeout_seconds,
        stream_model_load_timeout_seconds=request.stream_model_load_timeout_seconds,
        is_active=request.is_active,
        api_key=request.api_key,
    )
    result = await usecase.execute(usecase_request)
    return _convert_provider_response(result.provider)


@router.put(
    APIRoute.PROVIDER_BY_ID,
    response_model=ProviderResponse,
    responses={**ADMIN_ENDPOINT_RESPONSES, 400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def update_provider(
    provider_id: ProviderId,
    request: UpdateProviderRequest,
    usecase: UpdateProviderUseCase = Depends(get_update_provider_usecase),
) -> ProviderResponse:
    """Update a provider (admin only)."""
    _ensure_not_reserved(provider_id)
    usecase_request = UpdateProviderUseCaseRequest(
        provider_id=provider_id,
        name=request.name,
        provider_type=request.provider_type,
        base_url=request.base_url,
        timeout_seconds=request.timeout_seconds,
        model_management_url=request.model_management_url,
        stream_first_token_timeout_seconds=request.stream_first_token_timeout_seconds,
        stream_inter_chunk_timeout_seconds=request.stream_inter_chunk_timeout_seconds,
        stream_model_load_timeout_seconds=request.stream_model_load_timeout_seconds,
        is_active=request.is_active,
        api_key=request.api_key,
    )
    result = await usecase.execute(usecase_request)
    return _convert_provider_response(result.provider)


@router.delete(
    APIRoute.PROVIDER_BY_ID,
    response_model=DeleteProviderResponse,
    responses={**ADMIN_ENDPOINT_RESPONSES, 400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def delete_provider(
    provider_id: ProviderId,
    usecase: DeleteProviderUseCase = Depends(get_delete_provider_usecase),
) -> DeleteProviderResponse:
    """Delete a provider (admin only)."""
    _ensure_not_reserved(provider_id)
    request = DeleteProviderUseCaseRequest(provider_id=provider_id)
    await usecase.execute(request)
    return DeleteProviderResponse(success=True)


@status_router.get(
    APIRoute.PROVIDER_STATUS,
    response_model=ProviderRuntimeStatusResponse,
    responses={**ADMIN_ENDPOINT_RESPONSES, 404: {"model": ErrorResponse}},
    dependencies=[Depends(AccessControl(permit={UserRole.USER, UserRole.ADMIN}))],
)
async def get_provider_status(
    provider_id: ProviderId,
    usecase: GetProviderStatusUseCase = Depends(get_provider_status_usecase),
) -> ProviderRuntimeStatusResponse:
    """Get a provider's runtime performance telemetry for authenticated users.

    Capability absence or a transient telemetry fetch failure are both
    reported as 200 OK payloads; only provider resolution failures error.
    """
    request = GetProviderStatusUseCaseRequest(provider_id=provider_id)
    result = await usecase.execute(request)
    return ProviderRuntimeStatusResponse(
        provider_id=result.provider_id,
        supported=result.supported,
        checked_at=result.checked_at,
        performance=result.performance,
    )


@router.get(
    APIRoute.PROVIDER_LLAMA_SWAP_CONFIG,
    response_model=LlamaSwapConfigReadbackResponse,
    responses=ADMIN_ENDPOINT_RESPONSES | {404: {"model": ErrorResponse}},
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def get_llama_swap_config(
    provider_id: ProviderId,
    usecase: GetLlamaSwapConfigUseCase = Depends(get_llama_swap_config_usecase),
) -> LlamaSwapConfigReadbackResponse:
    """Read a provider's narrow llama-swap cold-start configuration snapshot."""
    result = await usecase.execute(GetLlamaSwapConfigUseCaseRequest(provider_id=provider_id))
    return LlamaSwapConfigReadbackResponse(
        **result.config.model_dump(),
        recommendation=result.recommendation,
    )


@router.post(
    APIRoute.PROVIDER_MODEL_TEST,
    response_model=ProviderDraftModelTestResponse,
    responses={
        **ADMIN_ENDPOINT_RESPONSES,
        400: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        504: {"model": ErrorResponse},
    },
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def test_provider_draft_model(
    request: ProviderDraftModelTestRequest,
    usecase: ProviderDraftModelTestUseCase = Depends(get_test_provider_draft_model_usecase),
) -> ProviderDraftModelTestResponse:
    """Test the current unsaved provider draft without persistence."""
    result = await usecase.execute(ProviderDraftModelTestUseCaseRequest(**request.model_dump(exclude_unset=True)))
    return ProviderDraftModelTestResponse.model_validate(
        {
            "models": [ProviderDraftModel(id=model_id) for model_id in result.models],
            "warnings": result.warnings,
            "model_test_status": result.model_test_status,
            "model_test_error_code": result.model_test_error_code,
            "llama_swap_compatibility": result.llama_swap_compatibility,
        }
    )

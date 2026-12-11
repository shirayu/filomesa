from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, StreamingResponse

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_annotation_copy import (
    ModelAnnotationCopyRequest,
    ModelAnnotationCopyResult,
)
from filomesa.domain.value_objects.model_catalog import ModelCatalog
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_identity import build_model_annotation_key, build_model_match_key
from filomesa.domain.value_objects.model_metadata import ModelCapabilities, resolve_model_capabilities
from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.infrastructure.error_context import (
    get_or_create_error_runtime_context,
    stream_with_error_context,
)
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.user_setting import user_setting_response_from_usecase
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_copy_model_annotation_usecase,
    get_list_model_catalog_usecase,
    get_list_models_usecase,
    get_load_model_usecase,
    get_stream_running_models_usecase,
    get_unload_model_usecase,
    get_update_user_setting_usecase,
)
from filomesa.presentation.model_identifier import parse_model_identifier
from filomesa.presentation.schemas.error import CHAT_ENDPOINT_RESPONSES
from filomesa.presentation.schemas.requests.model_management import (
    LoadModelRequest,
    UnloadModelRequest,
)
from filomesa.presentation.schemas.requests.user_setting import UpdateModelUserMetadataRequest
from filomesa.presentation.schemas.responses.model_catalog import (
    ListModelsResponse,
    LoadModelResponse,
    ModelResponse,
    RunningModelLoadingEntry,
    RunningModelsStreamEvent,
    UnloadModelResponse,
)
from filomesa.presentation.schemas.responses.user_setting import UserSettingResponse
from filomesa.usecase.chat import (
    CopyModelAnnotationUseCase,
    CopyModelAnnotationUseCaseRequest,
    ListModelCatalogUseCase,
    ListModelCatalogUseCaseRequest,
    ListModelsUseCase,
    ListModelsUseCaseRequest,
    LoadModelUseCase,
    LoadModelUseCaseRequest,
    StreamRunningModelsUseCase,
    StreamRunningModelsUseCaseRequest,
    UnloadModelUseCase,
    UnloadModelUseCaseRequest,
)
from filomesa.usecase.chat.chat_parameter_signals import extract_chat_parameter_signals
from filomesa.usecase.user_setting_update import (
    UpdateModelUserMetadataUseCaseRequest,
    UpdateUserSettingUseCase,
)

router = APIRouter(prefix=APIPrefix.API, tags=[APITag.CHAT])


@router.get(
    APIRoute.CHAT_MODELS,
    response_model=ListModelsResponse,
    responses=CHAT_ENDPOINT_RESPONSES,
)
async def list_models(
    current_user: User = Depends(get_current_user),
    usecase: ListModelsUseCase = Depends(get_list_models_usecase),
):
    """List available models."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)
    request = ListModelsUseCaseRequest(user_id=current_user.id)
    result = await usecase.execute(request)
    models = [_convert_model_response(model) for model in result.models]
    return ListModelsResponse(models=models, partial_errors=result.partial_errors, availability=result.availability)


@router.get(
    APIRoute.CHAT_MODELS_CATALOG,
    response_model=ModelCatalog,
    responses=CHAT_ENDPOINT_RESPONSES,
)
async def list_model_catalog(
    current_user: User = Depends(get_current_user),
    usecase: ListModelCatalogUseCase = Depends(get_list_model_catalog_usecase),
) -> ModelCatalog:
    """List the management model catalog."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)
    result = await usecase.execute(ListModelCatalogUseCaseRequest(user_id=current_user.id))
    return result.catalog


@router.post(
    APIRoute.CHAT_MODELS_ANNOTATION_COPY,
    response_model=ModelAnnotationCopyResult,
    responses=CHAT_ENDPOINT_RESPONSES,
)
async def copy_model_annotation(
    request: ModelAnnotationCopyRequest,
    current_user: User = Depends(get_current_user),
    usecase: CopyModelAnnotationUseCase = Depends(get_copy_model_annotation_usecase),
) -> ModelAnnotationCopyResult:
    """Manually copy a source model annotation into one or more canonical models."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)
    result = await usecase.execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=current_user.id,
            command=request,
        )
    )
    return result.result


@router.put(
    APIRoute.CHAT_MODELS_USER_METADATA,
    response_model=UserSettingResponse,
    responses=CHAT_ENDPOINT_RESPONSES,
)
async def update_model_user_metadata(
    request: UpdateModelUserMetadataRequest,
    current_user: User = Depends(get_current_user),
    usecase: UpdateUserSettingUseCase = Depends(get_update_user_setting_usecase),
) -> UserSettingResponse:
    """Update user-owned model metadata and return the full setting snapshot."""
    if current_user.id is None:
        raise AppException(AuthErrorCode.USER_ID_MISSING)
    result = await usecase.execute(
        UpdateModelUserMetadataUseCaseRequest(user_id=current_user.id, **request.get_set_fields())
    )
    return user_setting_response_from_usecase(result)


@router.get(
    APIRoute.CHAT_MODELS_RUNNING_STREAM,
    responses={
        204: {"description": "No provider supports model status delivery"},
        200: {
            "description": "SSE stream of running model snapshots",
            "content": {
                "text/event-stream": {
                    "schema": {"$ref": f"#/components/schemas/{RunningModelsStreamEvent.__name__}"},
                }
            },
        },
        **CHAT_ENDPOINT_RESPONSES,
    },
)
async def stream_running_models(  # lint: allow-e2e-sse-no-abort - e2e fixture returns finite SSE
    current_user: User = Depends(get_current_user),
    usecase: StreamRunningModelsUseCase = Depends(get_stream_running_models_usecase),
    *,
    http_request: Request,
):
    """Stream running model snapshots as server-sent events."""
    if not usecase.supports_model_status_stream():
        return Response(status_code=204)

    request = StreamRunningModelsUseCaseRequest()

    async def _generate():
        async for response in usecase.execute(request):
            event = RunningModelsStreamEvent(
                running_models=response.running_models,
                loading_models=[
                    RunningModelLoadingEntry(
                        model_id=entry.model_id,
                        progress_fraction=entry.progress_fraction,
                        message=entry.message,
                        loading_elapsed_ms=entry.loading_elapsed_ms,
                    )
                    for entry in response.loading_models
                ],
                paused_models=response.paused_models,
                catalog_refresh_required=response.catalog_refresh_required,
            )
            yield f"data: {event.model_dump_json()}\n\n"

    runtime_context = get_or_create_error_runtime_context(http_request)
    return StreamingResponse(
        stream_with_error_context(_generate(), runtime_context),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.post(
    APIRoute.CHAT_MODELS_LOAD,
    response_model=LoadModelResponse,
    responses=CHAT_ENDPOINT_RESPONSES,
)
async def load_model(
    request: LoadModelRequest,
    current_user: User = Depends(get_current_user),
    usecase: LoadModelUseCase = Depends(get_load_model_usecase),
):
    """Load a model through its configured provider."""
    usecase_request = LoadModelUseCaseRequest(
        model_identifier=parse_model_identifier(request.model_id, field_name="model_id")
    )
    result = await usecase.execute(usecase_request)
    return LoadModelResponse(success=result.success, model_id=result.model_id)


@router.post(
    APIRoute.CHAT_MODELS_UNLOAD,
    response_model=UnloadModelResponse,
    responses=CHAT_ENDPOINT_RESPONSES,
)
async def unload_model(
    request: UnloadModelRequest,
    current_user: User = Depends(get_current_user),
    usecase: UnloadModelUseCase = Depends(get_unload_model_usecase),
):
    """Unload a model through its configured provider."""
    usecase_request = UnloadModelUseCaseRequest(
        model_identifier=parse_model_identifier(request.model_id, field_name="model_id")
    )
    result = await usecase.execute(usecase_request)
    return UnloadModelResponse(
        success=result.success,
        model_id=result.model_id,
        blocked_by_active_lease=result.blocked_by_active_lease,
    )


def _convert_model_response(
    model: ProviderModel,
    capabilities: ModelCapabilities | None = None,
) -> ModelResponse:
    model_id = getattr(model, "id", None)
    provider = _extract_provider_id(model_id) if isinstance(model_id, str) else None
    model_family = getattr(model, "model_family", None)
    estimated_vram_bytes = getattr(model, "estimated_vram_bytes", None)
    file_size_bytes = getattr(model, "file_size_bytes", None)
    provider_id = getattr(model, "provider_id", None)
    provider_name = getattr(model, "provider_name", None)
    provider_type = getattr(model, "provider_type", None)
    supports_model_management = getattr(model, "supports_model_management", False)
    context_window_tokens = getattr(model, "context_window_tokens", None)
    context_window_source = getattr(model, "context_window_source", None)
    input_limit_tokens = getattr(model, "input_limit_tokens", None)
    input_limit_source = getattr(model, "input_limit_source", None)
    resolved_capabilities = getattr(model, "capabilities", None)
    if not isinstance(resolved_capabilities, ModelCapabilities):
        resolved_capabilities = None

    try:
        data = model.model_dump()
    except AttributeError:
        data = dict(model)
    # Raw upstream provider extensions (e.g. llama-swap's `context_length`,
    # `architecture`, `capabilities`, `meta`) are internal resolver inputs, not part of
    # the public contract; only the resolved typed fields set below are
    # allowed to reach ModelResponse.
    data.pop("context_length", None)
    data.pop("architecture", None)
    data.pop("meta", None)
    data.pop("supported_parameters", None)
    data.pop("capability_resolution", None)
    recommended_chat_params = extract_chat_parameter_signals(model)
    data["provider"] = provider
    data["provider_id"] = provider_id
    data["model_family"] = model_family
    data["estimated_vram_bytes"] = estimated_vram_bytes
    data["file_size_bytes"] = file_size_bytes
    data["provider_name"] = provider_name
    data["provider_type"] = provider_type
    if isinstance(model_id, str):
        data["canonical_model_key"] = build_model_annotation_key(model_id)
        data["model_match_key"] = build_model_match_key(model_id)
    data["supports_model_management"] = supports_model_management
    data["capabilities"] = capabilities or resolved_capabilities or resolve_model_capabilities()
    data["context_window_tokens"] = context_window_tokens
    data["context_window_source"] = context_window_source
    data["input_limit_tokens"] = input_limit_tokens
    data["input_limit_source"] = input_limit_source
    data["recommended_chat_params"] = recommended_chat_params
    return ModelResponse(**data)


# lint: primitive-type-exempt - provider model IDs retain upstream opaque string semantics
def _extract_provider_id(model_id: str) -> str | None:
    identifier = ModelIdentifier.parse(model_id)
    return None if identifier.is_default_provider() else identifier.provider_id

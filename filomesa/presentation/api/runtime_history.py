"""Canonical durable runtime history endpoints."""

from collections.abc import Mapping

from fastapi import Depends

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.domain.value_objects.identifiers import MediaAssetId, SessionId
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.runtime_history_contract import (
    RuntimeHistoryProbeResult,
    RuntimeHistorySettled,
    RuntimeHistoryUnsettled,
)
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APITag
from filomesa.presentation.dependencies.chat_usecase_dependencies import (
    get_probe_runtime_history_usecase,
    get_runtime_history_usecase,
)
from filomesa.presentation.mappers import build_chat_message_response_list
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.responses.runtime_history import (
    RuntimeHistoryResultResponse,
    RuntimeHistorySettledResponse,
)
from filomesa.usecase.chat.get_runtime_history import (
    GetRuntimeHistoryRequest,
    GetRuntimeHistoryUseCase,
    ProbeRuntimeHistoryUseCase,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


@router.runtime_endpoint(
    RuntimeEndpointId.RUNTIME_HISTORY,
    response_model=RuntimeHistoryResultResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def get_runtime_history(
    session_id: SessionId,
    current_user: User = Depends(get_current_user),
    usecase: GetRuntimeHistoryUseCase = Depends(get_runtime_history_usecase),
) -> RuntimeHistoryResultResponse:
    assert current_user.id is not None
    result = await usecase.execute(
        GetRuntimeHistoryRequest(
            session_id=session_id,
            user_id=current_user.id,
        )
    )
    if isinstance(result, RuntimeHistoryUnsettled):
        return result
    return await _build_settled_response(result.history, result.media_part_metadata)


async def _build_settled_response(
    result: RuntimeHistorySettled,
    media_part_metadata: Mapping[MediaAssetId, MediaAssetPartMetadata],
) -> RuntimeHistorySettledResponse:
    return RuntimeHistorySettledResponse(
        status=result.status,
        session_id=result.session_id,
        revision=result.revision,
        settlement_generation=result.settlement_generation,
        selection=result.selection,
        messages=tuple(await build_chat_message_response_list(result.messages, media_part_metadata)),
        workflow_history=result.workflow_history,
        action_settlement=result.action_settlement,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.RUNTIME_HISTORY_PROBE,
    response_model=RuntimeHistoryProbeResult,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def probe_runtime_history(
    session_id: SessionId,
    current_user: User = Depends(get_current_user),
    usecase: ProbeRuntimeHistoryUseCase = Depends(get_probe_runtime_history_usecase),
) -> RuntimeHistoryProbeResult:
    assert current_user.id is not None
    return await usecase.execute(
        GetRuntimeHistoryRequest(
            session_id=session_id,
            user_id=current_user.id,
        )
    )

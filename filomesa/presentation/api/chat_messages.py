from fastapi import Depends, Request
from fastapi.responses import StreamingResponse

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionId,
    generate_action_id,
    generate_request_correlation_id,
)
from filomesa.infrastructure.error_context import (
    bind_error_runtime_context,
    get_or_create_error_runtime_context,
    reset_error_runtime_context,
    stream_chat_with_error_context,
)
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_continue_assistant_message_usecase,
    get_send_chat_message_usecase,
)
from filomesa.presentation.mappers import build_domain_messages
from filomesa.presentation.model_identifier import parse_model_identifier
from filomesa.presentation.runtime_contract import RuntimeEndpointId
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.requests.chat import AssistantPatchContentPart, UserPatchContentPart
from filomesa.presentation.schemas.requests.durable_chat import (
    ContinueAssistantMessageRequest,
    SendChatMessageRequest,
)
from filomesa.presentation.schemas.responses.streaming import streaming_response_schema
from filomesa.presentation.streaming import serialize_chat_stream
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseRequest,
)
from filomesa.usecase.chat.continue_assistant_message_contract import (
    ProviderRequestPatch,
    ProviderRequestPatchMessage,
)
from filomesa.usecase.chat.send_chat_message import (
    SendChatMessageUseCase,
    SendChatMessageUseCaseRequest,
)

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


def _widen_patch_message_parts(
    parts: list[UserPatchContentPart] | list[AssistantPatchContentPart],
) -> list[ContentPart]:
    """Widen a role-narrowed patch message parts list to the domain ContentPart union."""
    return list(parts)


@router.runtime_endpoint(
    RuntimeEndpointId.STREAM_OPEN,
    responses={
        200: {
            "description": "Streaming chat completion response",
            "content": {
                "text/event-stream": {
                    "schema": streaming_response_schema(),
                }
            },
        },
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def send_chat_message(  # lint: allow-e2e-sse-no-abort - e2e tests rely on this stream for chat responses
    http_request: Request,
    session_id: SessionId,
    request: SendChatMessageRequest,
    current_user: User = Depends(get_current_user),
    usecase: SendChatMessageUseCase = Depends(get_send_chat_message_usecase),
):
    """Send a chat message and stream the assistant response."""
    assert current_user.id is not None
    (domain_msg,) = build_domain_messages([request.message])
    action_id = generate_action_id()
    request_correlation_id = generate_request_correlation_id()
    usecase_request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=domain_msg,
        user_id=current_user.id,
        model_identifier=parse_model_identifier(request.model, field_name="model"),
        params=request.params,
        assistant_message_id=request.assistant_message_id,
        expected_revision=request.expected_revision,
        capabilities=request.capabilities,
        provider_request_options=request.provider_request_options,
        chat_prompt_config=request.chat_prompt_config,
        action_kind=request.action_kind,
        action_id=action_id,
        request_correlation_id=request_correlation_id,
        target=request.target,
    )
    runtime_context = get_or_create_error_runtime_context(
        http_request,
        request_correlation_id=request_correlation_id,
        action_id=action_id,
        session_id=session_id,
    )
    context_token = bind_error_runtime_context(runtime_context)
    try:
        result = await usecase.execute(usecase_request)
    finally:
        reset_error_runtime_context(context_token)
    return StreamingResponse(
        serialize_chat_stream(stream_chat_with_error_context(result.completion, runtime_context)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


@router.runtime_endpoint(
    RuntimeEndpointId.STREAM_CONTINUE,
    responses={
        200: {
            "description": "Streaming assistant continuation response",
            "content": {
                "text/event-stream": {
                    "schema": streaming_response_schema(),
                }
            },
        },
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
async def continue_assistant_message(  # lint: allow-e2e-sse-no-abort - continue stream has E2E coverage
    request_context: Request,
    session_id: SessionId,
    message_id: MessageId,
    request: ContinueAssistantMessageRequest,
    current_user: User = Depends(get_current_user),
    usecase: ContinueAssistantMessageUseCase = Depends(get_continue_assistant_message_usecase),
):
    """Continue a persisted assistant message and stream the generated suffix."""
    assert current_user.id is not None
    patch = None
    if request.provider_request_patch is not None:
        patch = ProviderRequestPatch(
            params=request.provider_request_patch.params,
            request_messages=[
                ProviderRequestPatchMessage(role=message.role, parts=_widen_patch_message_parts(message.parts))
                for message in request.provider_request_patch.request_messages or []
            ],
            request_messages_mode=request.provider_request_patch.request_messages_mode,
        )
    action_id = generate_action_id()
    request_correlation_id = generate_request_correlation_id()
    usecase_request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=message_id,
        assistant_message_id=request.assistant_message_id,
        user_id=current_user.id,
        edited_content=request.edited_content,
        delete_source_after_continue=request.delete_source_after_continue,
        expected_revision=request.expected_revision,
        model_identifier=parse_model_identifier(request.model, field_name="model"),
        params=request.params,
        capabilities=request.capabilities,
        provider_request_patch=patch,
        chat_prompt_config=request.chat_prompt_config,
        action_id=action_id,
        request_correlation_id=request_correlation_id,
        target=request.target,
    )
    runtime_context = get_or_create_error_runtime_context(
        request_context,
        request_correlation_id=request_correlation_id,
        action_id=action_id,
        session_id=session_id,
    )
    context_token = bind_error_runtime_context(runtime_context)
    try:
        result = await usecase.execute(usecase_request)
    finally:
        reset_error_runtime_context(context_token)
    return StreamingResponse(
        serialize_chat_stream(stream_chat_with_error_context(result.completion, runtime_context)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )

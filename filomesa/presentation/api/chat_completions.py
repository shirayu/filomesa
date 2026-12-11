from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.chat_request import ChatCompletionParameters
from filomesa.infrastructure.error_context import (
    bind_error_runtime_context,
    get_or_create_error_runtime_context,
    reset_error_runtime_context,
    stream_with_error_context,
)
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_chat_completion_usecase,
)
from filomesa.presentation.model_identifier import parse_model_identifier
from filomesa.presentation.schemas.error import CHAT_ENDPOINT_RESPONSES
from filomesa.presentation.schemas.requests.chat_completion import ChatCompletionRequest
from filomesa.presentation.schemas.responses.streaming import streaming_response_schema
from filomesa.presentation.streaming import serialize_chat_stream
from filomesa.usecase.chat import (
    ChatCompletionUseCase,
    ChatCompletionUseCaseRequest,
)

router = APIRouter(prefix=APIPrefix.API, tags=[APITag.CHAT])


@router.post(
    APIRoute.CHAT_COMPLETIONS,
    responses={
        200: {
            "description": "Streaming chat completion response",
            "content": {
                "text/event-stream": {
                    "schema": streaming_response_schema(),
                }
            },
        },
        **CHAT_ENDPOINT_RESPONSES,
    },
)
async def chat_completions(  # lint: allow-e2e-sse-no-abort - e2e tests rely on this stream for chat responses
    request: ChatCompletionRequest,
    current_user: User = Depends(get_current_user),
    usecase: ChatCompletionUseCase = Depends(get_chat_completion_usecase),
    *,
    http_request: Request,
):
    """Handle chat completions requests.

    The streaming response includes StreamingMetadata chunks with generation metrics.
    """
    payload = request.model_dump(exclude_none=True)
    model_value = payload.pop("model")
    assert current_user.id is not None

    usecase_request = ChatCompletionUseCaseRequest(
        model_identifier=parse_model_identifier(model_value, field_name="model"),
        completion_params=ChatCompletionParameters.model_validate(payload),
        user_id=current_user.id,
    )
    runtime_context = get_or_create_error_runtime_context(http_request)
    context_token = bind_error_runtime_context(runtime_context)
    try:
        result = await usecase.execute(usecase_request)
    finally:
        reset_error_runtime_context(context_token)

    if result.is_streaming:
        from collections.abc import AsyncGenerator

        assert isinstance(result.completion, AsyncGenerator)
        return StreamingResponse(
            serialize_chat_stream(stream_with_error_context(result.completion, runtime_context)),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
        )
    else:
        return result.completion

"""Independent acceptance tests for public chat completion error observability."""

import json
from collections.abc import AsyncGenerator
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import Request
from fastapi.responses import StreamingResponse

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ExternalApiErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.streaming_error import StreamingErrorType
from filomesa.infrastructure.error_context import get_current_error_occurrence_context
from filomesa.infrastructure.providers.streaming_error_serializer import format_stream_error
from filomesa.presentation.api.chat_completions import chat_completions
from filomesa.presentation.schemas.requests.chat_completion import ChatCompletionRequest
from filomesa.usecase.chat import ChatCompletionUseCase, ChatCompletionUseCaseResponse


def _request() -> Request:
    settings = SimpleNamespace(environment="development", error_debug_details_enabled=False)
    app = SimpleNamespace(state=SimpleNamespace(settings=settings))
    return Request({"type": "http", "path": "/api/chat/completions", "headers": [], "app": app})


def _chat_request() -> ChatCompletionRequest:
    return ChatCompletionRequest.model_validate(
        {
            "model": "provider/model",
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": True,
        }
    )


@pytest.mark.asyncio
async def test_chat_completion_admission_failure_has_request_occurrence_context(
    sample_user: User,
) -> None:
    usecase = AsyncMock(spec=ChatCompletionUseCase)
    usecase.execute.side_effect = AppException(ServerErrorCode.INTERNAL_ERROR, "admission failed")
    request = _request()

    with pytest.raises(AppException):
        await chat_completions(_chat_request(), sample_user, usecase, http_request=request)

    assert request.state.error_occurrence_context.error_id


@pytest.mark.asyncio
async def test_chat_completion_sse_reuses_request_occurrence_for_terminal_error(
    sample_user: User,
) -> None:
    request = _request()
    usecase = AsyncMock(spec=ChatCompletionUseCase)
    observed_contexts: list[object] = []

    async def _stream() -> AsyncGenerator[ChatStreamEvent]:
        observed_contexts.append(get_current_error_occurrence_context())
        yield format_stream_error(
            AppException(ExternalApiErrorCode.OPENAI_TIMEOUT, "provider timeout"),
            StreamingErrorType.TIMEOUT_ERROR,
        )

    usecase.execute.return_value = ChatCompletionUseCaseResponse(completion=_stream(), is_streaming=True)

    response = await chat_completions(_chat_request(), sample_user, usecase, http_request=request)
    assert isinstance(response, StreamingResponse)
    chunks: list[str] = []
    async for chunk in response.body_iterator:
        if isinstance(chunk, bytes):
            chunks.append(chunk.decode())
        elif isinstance(chunk, str):
            chunks.append(chunk)
        else:
            chunks.append(chunk.tobytes().decode())
    payload = json.loads("".join(chunks).removeprefix("data: ").strip())

    assert observed_contexts[0] is not None
    assert payload["error"]["error_id"] == str(request.state.error_occurrence_context.error_id)

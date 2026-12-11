"""Endpoint contracts for post-start send and continuation stream failures."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi.responses import StreamingResponse
from starlette.requests import Request

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_action_contract import ContinueActionTarget, SendActionTarget
from filomesa.domain.value_objects.durable_action_target import edited_content_digest
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.presentation.api.chat_messages import continue_assistant_message, send_chat_message
from filomesa.presentation.schemas.requests.chat import SaveChatMessageRequest
from filomesa.presentation.schemas.requests.durable_chat import ContinueAssistantMessageRequest, SendChatMessageRequest
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseResponse,
)
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseResponse
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


async def _chunks(response: StreamingResponse) -> list[str]:
    chunks: list[str] = []
    async for chunk in response.body_iterator:
        assert isinstance(chunk, str)
        chunks.append(chunk)
    return chunks


async def _failing_completion() -> AsyncGenerator[ChatStreamEvent]:
    yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"partial"}}]}\n\n')
    raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "persistence failed")


@pytest.mark.asyncio
async def test_send_chat_message_persistence_failure_is_stream_error_frame(sample_user: User) -> None:
    usecase: AsyncMock = AsyncMock(spec=SendChatMessageUseCase)
    usecase.execute.return_value = SendChatMessageUseCaseResponse(completion=_failing_completion())
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    request = SendChatMessageRequest(
        action_kind=DurableActionKind.SEND,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
        model="openai/gpt-4",
        params=ChatParams(),
        assistant_message_id=assistant_message_id,
        expected_revision=1,
        capabilities=ModelCapabilities(image_input=CapabilitySupport.UNSUPPORTED),
        message=SaveChatMessageRequest(
            id=message_id,
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            continuation_source_message_id=None,
            edited_source_message_id=None,
            parent_chat_message_id=None,
            created_at=datetime.now(UTC),
        ),
        chat_prompt_config=None,
    )

    response = await send_chat_message(
        http_request=Request({"type": "http", "path": "/api/test", "headers": []}),
        session_id=session_id,
        request=request,
        current_user=sample_user,
        usecase=usecase,
    )
    chunks = await _chunks(response)

    assert response.status_code == 200
    assert len(chunks) == 3
    assert json.loads(chunks[1].removeprefix("data: ").strip())["error"]["error_code"] == (
        "error.database.constraintViolation"
    )
    assert chunks.count("data: [DONE]\n\n") == 1


@pytest.mark.asyncio
async def test_continue_assistant_message_persistence_failure_is_stream_error_frame(sample_user: User) -> None:
    usecase: AsyncMock = AsyncMock(spec=ContinueAssistantMessageUseCase)
    usecase.execute.return_value = ContinueAssistantMessageUseCaseResponse(completion=_failing_completion())
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    request = ContinueAssistantMessageRequest(
        target=ContinueActionTarget(
            action_kind=DurableActionKind.CONTINUE,
            source_assistant_message_id=message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
            delete_source=True,
            edited_content_digest=edited_content_digest("Edited prefix"),
        ),
        assistant_message_id=assistant_message_id,
        expected_revision=1,
        edited_content="Edited prefix",
        delete_source_after_continue=True,
        model="openai/gpt-4",
        params=ChatParams(),
        capabilities=ModelCapabilities(image_input=CapabilitySupport.UNSUPPORTED),
        chat_prompt_config=None,
    )

    response = await continue_assistant_message(
        request_context=Request({"type": "http", "path": "/api/test", "headers": []}),
        session_id=session_id,
        message_id=message_id,
        request=request,
        current_user=sample_user,
        usecase=usecase,
    )
    chunks = await _chunks(response)

    assert response.status_code == 200
    assert len(chunks) == 3
    assert json.loads(chunks[1].removeprefix("data: ").strip())["error"]["error_code"] == (
        "error.database.constraintViolation"
    )
    assert chunks.count("data: [DONE]\n\n") == 1

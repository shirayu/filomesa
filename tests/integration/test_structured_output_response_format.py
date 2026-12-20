"""Real-database regressions for the response_format send, record, and continue contract."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionChunk
from openai.types.chat.chat_completion_chunk import Choice as ChunkChoice
from openai.types.chat.chat_completion_chunk import ChoiceDelta
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCase
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.conftest import create_test_user
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.openai import StubAsyncStream

# Literal oracle, independent of the production serialization path.
JSON_SCHEMA_FORMAT: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "response",
        "schema": {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]},
    },
}


async def _create_session(db_session: AsyncSession) -> tuple[uuid.UUID, uuid.UUID]:
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    db_session.add(
        InfraChatSession(
            id=session_id,
            user_id=user_id,
            title="Structured output",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
    )
    await db_session.commit()
    return user_id, session_id


def _provider_with_stub_openai_client() -> tuple[MagicMock, MagicMock]:
    """Real provider and streaming handler; only the OpenAI client is stubbed."""
    client = MagicMock(spec=AsyncOpenAI)
    client.chat = MagicMock()
    client.chat.completions.create = AsyncMock(
        side_effect=lambda **_: StubAsyncStream(
            [
                ChatCompletionChunk(
                    id="chunk-1",
                    object="chat.completion.chunk",
                    created=int(datetime.now(UTC).timestamp()),
                    model="gpt-4",
                    choices=[ChunkChoice(index=0, delta=ChoiceDelta(content='{"answer": "hi"}'), finish_reason="stop")],
                )
            ]
        )
    )
    provider = OpenAICompatibleProvider(openai_client=client, storage=FakeMediaStorage())
    registry = MagicMock()
    registry.resolve_identifier_async = AsyncMock(return_value=None)
    registry.resolve_async = AsyncMock(return_value=provider)
    return client, registry


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "action_kind",
    [
        DurableActionKind.SEND,
        DurableActionKind.EDIT_SUBMIT,
        DurableActionKind.RESEND,
        DurableActionKind.REGENERATE,
    ],
)
async def test_send_path_delivers_and_records_response_format_for_every_action_kind(
    db_session: AsyncSession, action_kind: DurableActionKind
) -> None:
    user_id, session_id = await _create_session(db_session)
    client, registry = _provider_with_stub_openai_client()
    uow = create_runtime_write_uow(lambda: db_session)
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=FakeMediaStorage(),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    assistant_message_id = uuid.uuid4()

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=ChatMessage(role=MessageRole.USER, parts=[TextPart(type=ContentPartType.TEXT, text="Q")]),
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4"),
            params=ChatParams.model_validate({"response_format": JSON_SCHEMA_FORMAT}),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
            action_kind=action_kind,
        )
    )
    async for _ in response.completion:
        pass

    assert client.chat.completions.create.call_args.kwargs["response_format"] == JSON_SCHEMA_FORMAT
    async with uow:
        stored = await uow.chat_message_by_id_query.get_message_in_session(session_id, assistant_message_id)
    assert stored is not None
    assert stored.generation_request is not None
    assert stored.generation_request.chat_params is not None
    assert stored.generation_request.chat_params.response_format == JSON_SCHEMA_FORMAT


@pytest.mark.asyncio
async def test_continue_rejects_source_message_stored_with_structured_output(db_session: AsyncSession) -> None:
    user_id, session_id = await _create_session(db_session)
    _, registry = _provider_with_stub_openai_client()
    uow = create_runtime_write_uow(lambda: db_session)
    send = SendChatMessageUseCase(
        uow=uow,
        storage=FakeMediaStorage(),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    assistant_message_id = uuid.uuid4()
    response = await send.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=ChatMessage(role=MessageRole.USER, parts=[TextPart(type=ContentPartType.TEXT, text="Q")]),
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4"),
            params=ChatParams.model_validate({"response_format": {"type": "json_object"}}),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )
    )
    async for _ in response.completion:
        pass
    continuation = ContinueAssistantMessageUseCase(
        uow=uow,
        storage=FakeMediaStorage(),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    with pytest.raises(AppException) as error:
        await continuation.execute(
            ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=assistant_message_id,
                user_id=user_id,
                expected_revision=3,
                model_identifier=ModelIdentifier.parse("openai/gpt-4"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                chat_prompt_config=None,
            )
        )

    assert error.value.error_code is ValidationErrorCode.FIELD_INVALID

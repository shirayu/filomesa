"""Every generation path leaves interrupted answers without output out of the provider request."""

from __future__ import annotations

import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.generation_record import GenerationResult
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.providers.openai_payload_builder import prepare_openai_api_messages
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session
from tests.unit.usecase.chat.continue_assistant_message_helpers import consume, make_usecase, stream_delta_factory

FAILED = {"failure": {"source": "server_observed"}}
REPORTED = {"failure": {"source": "client_reported"}}
ABORTED = {"finish_reason": "aborted"}
BLANK: list[dict[str, Any]] = [{"type": "text", "text": ""}]
REASONING_ONLY: list[dict[str, Any]] = [{"type": "reasoning", "thinking": "thought"}, *BLANK]
PARTIAL: list[dict[str, Any]] = [{"type": "text", "text": "partial"}]

CASES = [
    pytest.param(FAILED, BLANK, [], id="server-failure-empty"),
    pytest.param(REPORTED, REASONING_ONLY, [], id="client-failure-reasoning-only"),
    pytest.param(ABORTED, BLANK, [], id="aborted-empty"),
    pytest.param(FAILED, PARTIAL, [("assistant", "partial")], id="server-failure-partial"),
    pytest.param(ABORTED, PARTIAL, [("assistant", "partial")], id="aborted-partial"),
]


class Conversation:
    """Q1 -> interrupted answer -> Q2, with ids assigned up front."""

    def __init__(self, result: dict[str, Any], parts: list[dict[str, Any]]) -> None:
        self.user_id: UserId = uuid.uuid4()
        self.session_id: SessionId = uuid.uuid4()
        self.question = self.message(MessageRole.USER, [{"type": "text", "text": "Q1"}], None)
        self.interrupted = self.message(MessageRole.ASSISTANT, parts, self.question.id, result)
        self.follow_up = self.message(MessageRole.USER, [{"type": "text", "text": "Q2"}], self.interrupted.id)

    def message(
        self,
        role: MessageRole,
        parts: list[dict[str, Any]],
        parent_id: MessageId | None,
        result: dict[str, Any] | None = None,
    ) -> ChatMessage:
        content: list[ContentPart] = [parse_content_part(part) for part in parts]
        return ChatMessage(
            id=uuid.uuid4(),
            role=role,
            parts=content,
            parent_chat_message_id=parent_id,
            session_id=self.session_id,
            user_id=self.user_id,
            generation_result=GenerationResult.model_validate(result) if result else None,
        )

    async def seed(self, uow: StubUnitOfWork, *messages: ChatMessage) -> None:
        await uow.chat_session_command.create_session(make_session(self.session_id, self.user_id))
        for message in messages:
            await uow.chat_message_command.add_session_message(self.session_id, message)


def _provider() -> MagicMock:
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory("answer")
    return provider


def _wire(provider: MagicMock) -> list[tuple[str, str]]:
    """The request as the OpenAI-compatible adapter would send it; the adapter rejects contentless messages."""
    messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    return [(payload["role"], payload["content"]) for payload in prepare_openai_api_messages(messages)]


@pytest.mark.asyncio
@pytest.mark.parametrize("action_kind", [DurableActionKind.SEND, DurableActionKind.REGENERATE])
@pytest.mark.parametrize(("result", "parts", "kept"), CASES)
async def test_send_and_regenerate(
    action_kind: DurableActionKind,
    result: dict[str, Any],
    parts: list[dict[str, Any]],
    kept: list[tuple[str, str]],
) -> None:
    conversation = Conversation(result, parts)
    uow = StubUnitOfWork()
    provider = _provider()
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider
    already_saved = [conversation.follow_up] if action_kind is DurableActionKind.REGENERATE else []
    await conversation.seed(uow, conversation.question, conversation.interrupted, *already_saved)

    response = await SendChatMessageUseCase(
        uow=uow,
        storage=AsyncMock(spec=MediaStorageInterface),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    ).execute(
        SendChatMessageUseCaseRequest(
            session_id=conversation.session_id,
            message=conversation.follow_up,
            user_id=conversation.user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
            action_kind=action_kind,
        )
    )
    async for _ in response.completion:
        pass

    assert _wire(provider) == [("user", "Q1"), *kept, ("user", "Q2")]


@pytest.mark.asyncio
@pytest.mark.parametrize(("result", "parts", "kept"), CASES)
async def test_continuation(result: dict[str, Any], parts: list[dict[str, Any]], kept: list[tuple[str, str]]) -> None:
    conversation = Conversation(result, parts)
    source = conversation.message(
        MessageRole.ASSISTANT, [{"type": "text", "text": "prefix"}], conversation.follow_up.id, FAILED
    )
    assert source.id is not None
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = _provider()
    await conversation.seed(uow, conversation.question, conversation.interrupted, conversation.follow_up, source)

    response = await make_usecase(uow, provider).execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=conversation.session_id,
            source_message_id=source.id,
            user_id=conversation.user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    assert _wire(provider) == [("user", "Q1"), *kept, ("user", "Q2"), ("assistant", "prefix")]

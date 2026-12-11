"""Tests for SendChatMessageUseCase history building and tree traversal."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig, ChatPromptTemplate
from filomesa.domain.value_objects.chat_stream_event import StreamMetadataEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session


@pytest.mark.asyncio
async def test_send_chat_message_history_filters_out_other_branches_and_future_messages() -> None:
    """Test that SendChatMessageUseCase constructs chronological history by tracing parents,

    filtering out messages from other branches or future messages in the session.
    """
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    # Setup LLM Provider mock
    provider = MagicMock(spec=LLMProviderInterface)
    called_messages: list[ChatMessage] = []

    async def dummy_stream(messages: list[ChatMessage], *a: Any, **kw: Any):
        nonlocal called_messages
        called_messages = messages
        yield event_from_sse_fixture("response chunk")

    provider.stream_chat_from_messages.side_effect = dummy_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider
    registry.resolve_identifier_async.return_value = ModelIdentifier.parse("openai/gpt-4o")

    # Setup database entities
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()

    # Message tree structure:
    # A (user, id=1, parent=None)
    # └── B (assistant, id=2, parent=1)
    #     ├── C (user, id=3, parent=2)  <-- branch 1
    #     │   └── E (assistant, id=5, parent=3)
    #     └── D (user, id=4, parent=2)  <-- branch 2 (current request)

    msg_a = ChatMessage(
        id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="A")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    msg_b = ChatMessage(
        id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="B")],
        parent_chat_message_id=msg_a.id,
        created_at=datetime.now(UTC),
    )
    msg_c = ChatMessage(
        id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="C")],
        parent_chat_message_id=msg_b.id,
        created_at=datetime.now(UTC),
    )
    msg_e = ChatMessage(
        id=uuid.UUID("00000000-0000-0000-0000-000000000005"),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="E")],
        parent_chat_message_id=msg_c.id,
        created_at=datetime.now(UTC),
    )
    msg_d = ChatMessage(
        id=uuid.UUID("00000000-0000-0000-0000-000000000004"),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=msg_b.id,
        created_at=datetime.now(UTC),
    )

    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    for message in (msg_a, msg_b, msg_c, msg_e):
        await uow.chat_message_command.add_session_message(
            session_id,
            message.model_copy(update={"session_id": session_id, "user_id": user_id}),
        )

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=msg_d,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)

    # Consume async generator to trigger dummy_stream and assertion
    async for _ in response.completion:
        pass

    # Assert history building logic:
    # It must trace parent IDs from D (msg_d) and only include [msg_a, msg_b, msg_d].
    # Other branches (msg_c, msg_e) must be excluded.
    assert len(called_messages) == 3
    assert [message.parts for message in called_messages] == [msg_a.parts, msg_b.parts, msg_d.parts]
    registry.get.assert_called_once_with("openai")


@pytest.mark.asyncio
async def test_send_chat_message_history_includes_persisted_current_message() -> None:
    """The UoW-backed history includes the current user message after persistence."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    provider = MagicMock(spec=LLMProviderInterface)
    called_messages: list[ChatMessage] = []

    async def dummy_stream(messages: list[ChatMessage], *a: Any, **kw: Any):
        nonlocal called_messages
        called_messages = messages
        yield event_from_sse_fixture("response chunk")

    provider.stream_chat_from_messages.side_effect = dummy_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()

    msg_d = ChatMessage(
        id=uuid.UUID("00000000-0000-0000-0000-000000000004"),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="D")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )

    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=msg_d,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)

    async for _ in response.completion:
        pass

    assert [message.parts for message in called_messages] == [msg_d.parts]


@pytest.mark.asyncio
@pytest.mark.parametrize("parent_role", list(MessageRole))
async def test_send_chat_message_history_includes_persisted_non_generating_parent_role(
    parent_role: MessageRole,
) -> None:
    """A later generated send follows and includes any persisted non-generating parent role."""
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    called_messages: list[ChatMessage] = []

    async def dummy_stream(messages: list[ChatMessage], *a: Any, **kw: Any):
        nonlocal called_messages
        called_messages = messages
        yield event_from_sse_fixture("response chunk")

    provider.stream_chat_from_messages.side_effect = dummy_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    root = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="root")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    persisted_parent = ChatMessage(
        id=uuid.uuid4(),
        role=parent_role,
        parts=[TextPart(type=ContentPartType.TEXT, text=f"saved {parent_role.value}")],
        parent_chat_message_id=root.id,
        created_at=datetime.now(UTC),
    )
    current_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="generate")],
        parent_chat_message_id=persisted_parent.id,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    for message in (root, persisted_parent):
        await uow.chat_message_command.add_session_message(
            session_id,
            message.model_copy(update={"session_id": session_id, "user_id": user_id}),
        )

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=current_message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)
    async for _ in response.completion:
        pass

    assert [message.parts for message in called_messages] == [
        root.parts,
        persisted_parent.parts,
        current_message.parts,
    ]
    assert called_messages[1].role is parent_role


@pytest.mark.asyncio
async def test_saved_send_selects_history_and_applies_template_without_persisting_wrapped_current_text() -> None:
    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    provider_messages: list[Any] = []

    async def capture_provider_input(messages: list[Any], *args: Any, **kwargs: Any):
        provider_messages.extend(messages)
        yield StreamMetadataEvent(generation_request=GenerationRequestSnapshot(model="openai/gpt-4o"))
        yield event_from_sse_fixture("response chunk")

    provider.stream_chat_from_messages.side_effect = capture_provider_input
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider
    user_id, session_id = uuid.uuid4(), uuid.uuid4()
    previous = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="history")],
        session_id=session_id,
        user_id=user_id,
    )
    current = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="current")],
        parent_chat_message_id=previous.id,
    )
    assert current.id is not None
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, previous)
    assistant_message_id = uuid.uuid4()
    prompt_config = ChatPromptConfig(
        history_message_count=1,
        manual_prompt_template=ChatPromptTemplate(
            before_system="system:",
            after_system="!",
            before_user="<",
            after_user=">",
            before_assistant="continue:",
        ),
    )

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=current,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=prompt_config,
        )
    )
    async for _ in response.completion:
        pass

    assert [(message.role, message.text_content) for message in provider_messages] == [
        (MessageRole.SYSTEM, "system:!"),
        (MessageRole.ASSISTANT, "history"),
        (MessageRole.USER, "<current>"),
        (MessageRole.ASSISTANT, "continue:"),
    ]
    persisted_current = await uow.chat_message_by_id_query.get_message_in_session(session_id, current.id)
    assert persisted_current is not None
    assert persisted_current.text_content == "current"
    persisted_assistant = await uow.chat_message_by_id_query.get_message_in_session(session_id, assistant_message_id)
    assert persisted_assistant is not None
    assert persisted_assistant.generation_request is not None
    assert persisted_assistant.generation_request.chat_prompt_config == prompt_config
    assert persisted_assistant.generation_request.context_selection is not None
    assert persisted_assistant.generation_request.context_selection.message_ids == [previous.id]
    assert persisted_assistant.generation_request.context_selection.selected_message_count == 1

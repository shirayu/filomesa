from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncGenerator
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationStepKind
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import (
    consume,
    make_session,
    make_usecase,
    metadata_payloads,
    seed_branch,
    stream_delta_factory,
    text_message,
)


@pytest.mark.asyncio
async def test_continue_assistant_message_persists_sibling_with_edited_prefix() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"type":"metadata","generation_request":{"model":"openai/gpt-4o"}}\n\n')
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" suffix"}}]}\n\n')
        yield event_from_sse_fixture('data: {"type":"metadata","generation_result":{"finish_reason":"stop"}}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Original prefix",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content="Edited prefix",
            delete_source_after_continue=False,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [
        message
        for message in saved_messages
        if message.role == MessageRole.ASSISTANT and message.id != source_assistant.id
    ]
    assert len(generated) == 1
    assert generated[0].text_content == "Edited prefix suffix"
    assert generated[0].parent_chat_message_id == parent_user.id
    assert generated[0].continuation_source_message_id == source_assistant.id
    assert serialize_chat_stream_event(chunks[-1]) == "data: [DONE]\n\n"

    metadata = metadata_payloads(chunks)[-1]
    assert metadata["session_revision"] == 2
    assert (
        metadata["persistence_evidence"]["persisted_step_kind"]
        == PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST
    )
    assert metadata["persistence_evidence"]["session_revision"] == 2
    assert metadata["persistence_evidence"]["message_id"] == str(generated[0].id)
    assert metadata["evidence_by_step"][PersistedMutationStepKind.CONTINUATION_MESSAGE_PERSIST]["message_id"] == str(
        generated[0].id
    )
    persisted_metadata = metadata["persisted_message"]
    assert persisted_metadata["id"] == str(generated[0].id)
    assert persisted_metadata["parent_chat_message_id"] == str(parent_user.id)
    assert persisted_metadata["continuation_source_message_id"] == str(source_assistant.id)
    assert persisted_metadata["deleted_source_message_id"] is None
    persisted_chat_message = metadata["persisted_chat_message"]
    assert persisted_chat_message["id"] == str(generated[0].id)
    assert persisted_chat_message["parent_chat_message_id"] == str(parent_user.id)
    assert persisted_chat_message["parts"] == [
        {"id": str(generated[0].parts[0].id), "type": "text", "text": "Edited prefix suffix"}
    ]


@pytest.mark.asyncio
async def test_continue_assistant_message_uses_source_text_when_edited_content_is_null() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    provider.stream_chat_from_messages.side_effect = stream_delta_factory(" suffix")
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            edited_content=None,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    await consume(response.completion)

    provider_messages = provider.stream_chat_from_messages.call_args.kwargs["messages"]
    assert provider_messages[-1].text_content == "Original prefix"
    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [
        message
        for message in saved_messages
        if message.role == MessageRole.ASSISTANT and message.id != source_assistant.id
    ]
    assert generated[-1].text_content == "Original prefix suffix"


@pytest.mark.asyncio
async def test_continue_assistant_message_cancellation_before_delta_does_not_persist() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        await release_stream.wait()
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":"late"}}]}\n\n')

    provider.stream_chat_from_messages.side_effect = cancellable_stream
    usecase = make_usecase(uow, provider)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        )
    )
    pending = asyncio.create_task(anext(response.completion))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assistant_messages = [message for message in saved_messages if message.role == MessageRole.ASSISTANT]
    assert assistant_message_id not in {message.id for message in assistant_messages}


@pytest.mark.asyncio
async def test_persist_continuation_message_rejects_existing_assistant_with_different_payload() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    duplicate_id = uuid.uuid4()
    assert source_assistant.id is not None
    await uow.chat_message_command.add_session_message(
        session_id,
        text_message(
            message_id=duplicate_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            text="existing",
            parent_id=source_assistant.parent_chat_message_id,
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await persist_continuation_message(
            uow=uow,
            request=ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=source_assistant.id,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=duplicate_id,
                chat_prompt_config=None,
            ),
            source_message=source_assistant,
            full_content="new",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=False,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_continue_assistant_message_deletes_source_after_persisting_sibling() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" suffix"}}]}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Prefix",
        parent_id=parent_user.id,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=True,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert all(message.id != source_assistant.id for message in saved_messages)
    generated = [message for message in saved_messages if message.role == MessageRole.ASSISTANT]
    assert len(generated) == 1
    assert generated[0].parent_chat_message_id == parent_user.id
    persisted_metadata = metadata_payloads(chunks)[-1]["persisted_message"]
    assert persisted_metadata["deleted_source_message_id"] == str(source_assistant.id)
    assert persisted_metadata["continuation_source_message_id"] is None


@pytest.mark.asyncio
async def test_continue_assistant_message_rejects_non_assistant_source() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, user_message)
    assert user_message.id is not None

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=user_message.id,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                chat_prompt_config=None,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    provider.stream_chat_from_messages.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("source_setup", "expected_code"),
    [
        ("missing", ChatErrorCode.MESSAGE_NOT_FOUND),
        ("other_session", ChatErrorCode.MESSAGE_NOT_FOUND),
        ("other_user", ChatErrorCode.MESSAGE_NOT_FOUND),
    ],
)
async def test_continue_assistant_message_rejects_invalid_source_identity(
    source_setup: str,
    expected_code: ChatErrorCode,
) -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    source_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    if source_setup != "missing":
        source_assistant = text_message(
            message_id=source_id,
            session_id=uuid.uuid4() if source_setup == "other_session" else session_id,
            user_id=uuid.uuid4() if source_setup == "other_user" else user_id,
            role=MessageRole.ASSISTANT,
            text="Prefix",
            parent_id=None,
        )
        assert source_assistant.session_id is not None
        await uow.chat_message_command.add_session_message(source_assistant.session_id, source_assistant)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=source_id,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=uuid.uuid4(),
                chat_prompt_config=None,
            )
        )

    assert exc_info.value.error_code == expected_code
    provider.stream_chat_from_messages.assert_not_called()


@pytest.mark.asyncio
async def test_continue_assistant_message_persists_the_failed_answer_on_provider_stream_error() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any) -> AsyncGenerator[ChatStreamEvent]:
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" partial"}}]}\n\n')
        yield event_from_sse_fixture('data: {"error":{"message":"provider failed"}}\n\n')
        yield event_from_sse_fixture("data: [DONE]\n\n")

    provider.stream_chat_from_messages.side_effect = sse_stream
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    chunks = await consume(response.completion)

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert len(saved_messages) == 5
    failed = saved_messages[-1]
    assert failed.text_content == "Original prefix partial"
    assert failed.generation_result is not None
    assert failed.generation_result.failure is not None
    assert [payload["persisted_message"]["id"] for payload in metadata_payloads(chunks)] == [str(failed.id)]
    assert [str(chunk.kind) for chunk in chunks[-3:]] == ["metadata", "error", "done"]


@pytest.mark.asyncio
async def test_continue_assistant_message_persists_aborted_partial_without_deleting_source() -> None:
    uow = StubUnitOfWork(initialize_session_settlements=True)
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" suffix"}}]}\n\n')
        await release_stream.wait()

    provider.stream_chat_from_messages.side_effect = cancellable_stream
    usecase = make_usecase(uow, provider)

    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    parent_user = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        text="Question",
        parent_id=None,
    )
    source_assistant = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="Prefix",
        parent_id=parent_user.id,
    )
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(session_id, parent_user)
    await uow.chat_message_command.add_session_message(session_id, source_assistant)
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            assistant_message_id=assistant_message_id,
            user_id=user_id,
            expected_revision=1,
            delete_source_after_continue=True,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            chat_prompt_config=None,
        )
    )
    assert await anext(response.completion)
    pending = asyncio.create_task(anext(response.completion))
    await asyncio.sleep(0)
    pending.cancel()
    with pytest.raises(asyncio.CancelledError):
        await pending

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert any(message.id == source_assistant.id for message in saved_messages)
    generated = [message for message in saved_messages if message.id == assistant_message_id][0]
    assert generated.text_content == "Prefix suffix"
    assert generated.continuation_source_message_id == source_assistant.id
    assert generated.generation_result is not None
    assert generated.generation_result.finish_reason == "aborted"

"""Tests for ContinueAssistantMessageUseCase abort persistence."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Coroutine
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.generation_record import GenerationTelemetry, PartTelemetry
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat import continuation_streaming_finalize
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continue_assistant_message import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.stream_abort_persistence import (
    PersistedContinuationMessageResult,
    persist_aborted_continuation_partial,
)
from filomesa.usecase.chat.stream_persistence import AssistantStreamState, aborted_generation_result
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import make_usecase, seed_branch


@pytest.mark.asyncio
async def test_persist_aborted_continuation_partial_returns_none_when_persist_raises_app_exception(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def reject_persist(**kwargs: Any) -> PersistedContinuationMessageResult:
        del kwargs
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "stale")

    request = ContinueAssistantMessageUseCaseRequest(
        session_id=uuid.uuid4(),
        source_message_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        chat_prompt_config=None,
    )
    source_message = ChatMessage(
        id=request.source_message_id,
        session_id=request.session_id,
        user_id=request.user_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="prefix")],
    )
    state = AssistantStreamState()
    state.capture(event_from_sse_fixture('data: {"choices":[{"delta":{"content":" suffix"}}]}\n\n'), None)

    async def reject_cleanup(*args: Any, **kwargs: Any) -> object:
        close = getattr(args[0], "close", None)
        if callable(close):
            close()
        del kwargs
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "stale")

    monkeypatch.setattr("filomesa.usecase.chat.stream_abort_persistence.run_bounded_cleanup", reject_cleanup)

    with caplog.at_level(logging.WARNING):
        result = await persist_aborted_continuation_partial(
            persist_continuation_message=reject_persist,
            stream_state=state,
            request=request,
            source_message=source_message,
            assistant_prefix="prefix",
            timeout_seconds=1,
            logger=logging.getLogger(__name__),
        )

    assert result is None
    assert "Failed to persist aborted continuation stream partial" in caplog.text


@pytest.mark.asyncio
async def test_continue_assistant_message_abort_persist_timeout_keeps_source_and_returns_cancellation(
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Abort persistence timeout logs a warning, keeps the source, and preserves cancellation."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)
    release_stream = asyncio.Event()

    async def cancellable_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" suffix"}}]}\n\n')
        await release_stream.wait()

    async def never_persist(**kw: Any) -> Any:
        await asyncio.Event().wait()

    async def immediate_timeout(awaitable: Coroutine[Any, Any, Any], *, timeout: float) -> Any:
        awaitable.close()
        raise TimeoutError

    provider.stream_chat_from_messages.side_effect = cancellable_stream
    resource_supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)
    usecase = make_usecase(
        uow,
        provider,
        abort_persist_timeout_seconds=1,
        resource_supervisor=resource_supervisor,
    )
    monkeypatch.setattr(continuation_streaming_finalize, "persist_continuation_message", never_persist)
    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", immediate_timeout)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    caplog.set_level(logging.WARNING, logger="filomesa.usecase.chat.continue_assistant_message")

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
    assert assistant_message_id not in {message.id for message in saved_messages}
    assert "Timed out persisting aborted continuation stream partial" in caplog.text
    assert str(session_id) in caplog.text
    assert str(source_assistant.id) in caplog.text
    assert str(assistant_message_id) in caplog.text
    resource_supervisor.emit_runtime_resource_fatal.assert_called_once()
    cause = resource_supervisor.emit_runtime_resource_fatal.call_args.kwargs["cause"]
    assert "Timed out persisting aborted continuation stream partial" in cause
    assert str(session_id) in cause
    assert str(source_assistant.id) in cause
    assert str(assistant_message_id) in cause


@pytest.mark.asyncio
async def test_continue_assistant_message_abort_repersist_existing_assistant_is_noop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If cancellation happens after normal save, abort re-save treats the same continuation as success."""
    uow = StubUnitOfWork()
    provider = MagicMock(spec=LLMProviderInterface)

    async def sse_stream(*a: Any, **kw: Any):
        yield event_from_sse_fixture('data: {"choices":[{"delta":{"content":" suffix"}}]}\n\n')

    provider.stream_chat_from_messages.side_effect = sse_stream
    usecase = make_usecase(uow, provider)
    original_persist = persist_continuation_message
    first_call = True

    async def persist_then_cancel(**kw: Any) -> Any:
        nonlocal first_call
        persist_result = await original_persist(**kw)
        if first_call:
            first_call = False
            raise asyncio.CancelledError
        return persist_result

    monkeypatch.setattr(continuation_streaming_finalize, "persist_continuation_message", persist_then_cancel)
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None

    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_assistant.id,
            assistant_message_id=assistant_message_id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            chat_prompt_config=None,
        )
    )
    assert await anext(response.completion)
    with pytest.raises(asyncio.CancelledError):
        await anext(response.completion)

    saved_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    generated = [message for message in saved_messages if message.id == assistant_message_id]
    assert len(generated) == 1
    assert generated[0].text_content == "Original prefix suffix"


@pytest.mark.asyncio
async def test_continue_assistant_message_abort_rejects_existing_assistant_with_different_payload() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    assert source_assistant.id is not None
    existing_assistant = ChatMessage(
        id=assistant_message_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="different continuation")],
        parent_chat_message_id=source_assistant.parent_chat_message_id,
    )
    await uow.chat_message_command.add_session_message(session_id, existing_assistant)

    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        assistant_message_id=assistant_message_id,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        chat_prompt_config=None,
    )

    with pytest.raises(AppException) as exc_info:
        await persist_continuation_message(
            uow=uow,
            request=request,
            source_message=source_assistant,
            full_content="Original prefix suffix",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=False,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_continue_assistant_message_abort_retry_returns_existing_continuation_and_revision() -> None:
    """A repeated continuation abort persistence with identical payload is idempotent."""
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    answer_part_id = uuid.uuid4()
    generation_telemetry = GenerationTelemetry(
        part_telemetry={str(answer_part_id): PartTelemetry(source="answer")},
    )
    generation_result = aborted_generation_result(None)
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        assistant_message_id=assistant_message_id,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        chat_prompt_config=None,
    )
    persist_result = await persist_continuation_message(
        uow=uow,
        request=request,
        source_message=source_assistant,
        full_content="Original prefix suffix",
        reasoning_content="",
        generation_request=None,
        generation_result=generation_result,
        generation_telemetry=generation_telemetry,
        delete_source_after_continue=False,
    )

    retry_result = await persist_continuation_message(
        uow=uow,
        request=request,
        source_message=source_assistant,
        full_content="Original prefix suffix",
        reasoning_content="",
        generation_request=None,
        generation_result=generation_result,
        generation_telemetry=generation_telemetry,
        delete_source_after_continue=False,
    )

    assert persist_result.deleted_source_message_id is None
    assert retry_result.deleted_source_message_id is None
    assert persist_result.session_revision == 2
    assert retry_result.session_revision == 2
    assert retry_result.message == persist_result.message
    assert persist_result.evidence.persisted_step_kind == "abort_continuation_partial_persist"
    assert retry_result.evidence.persisted_step_kind == "abort_continuation_partial_persist"
    assert retry_result.evidence.replayed is True


@pytest.mark.asyncio
async def test_continue_assistant_message_abort_rejects_existing_assistant_after_later_revision() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    _, _, _, source_assistant = await seed_branch(uow, session_id=session_id, user_id=user_id)
    assistant_message_id = uuid.uuid4()
    answer_part_id = uuid.uuid4()
    generation_telemetry = GenerationTelemetry(
        part_telemetry={str(answer_part_id): PartTelemetry(source="answer")},
    )
    assert source_assistant.id is not None
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=source_assistant.id,
        assistant_message_id=assistant_message_id,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        chat_prompt_config=None,
    )
    await persist_continuation_message(
        uow=uow,
        request=request,
        source_message=source_assistant,
        full_content="Original prefix suffix",
        reasoning_content="",
        generation_request=None,
        generation_result=None,
        generation_telemetry=generation_telemetry,
        delete_source_after_continue=False,
    )
    session = await uow.chat_session_query.get_session_by_id(session_id)
    assert session is not None
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 3}))

    with pytest.raises(AppException) as exc_info:
        await persist_continuation_message(
            uow=uow,
            request=request,
            source_message=source_assistant,
            full_content="Original prefix suffix",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=generation_telemetry,
            delete_source_after_continue=False,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT

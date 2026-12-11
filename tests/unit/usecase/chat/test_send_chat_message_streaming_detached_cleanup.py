"""Cleanup failure contract tests for the detached durable response producer."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Coroutine
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.usecase.chat.send_chat_message_streaming_detached import detached_durable_response_generator
from filomesa.usecase.chat.send_chat_message_streaming_finalize import StreamContext
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind, PersistedMutationId
from tests.factories import make_session_revision, make_wire_model_id
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.persisted_mutation import make_persisted_mutation_evidence
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class RecordingSupervisor:
    """Run submitted producer work under the test's event loop."""

    def __init__(self) -> None:
        self.tasks: list[asyncio.Task[Any]] = []

    def submit(self, name: str, coro: Coroutine[Any, Any, Any]) -> str:
        self.tasks.append(asyncio.create_task(coro))
        return name

    async def join(self) -> None:
        await asyncio.gather(*self.tasks, return_exceptions=True)


def _context() -> StreamContext:
    return StreamContext(
        uow=StubUnitOfWork(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        parent_message_id=uuid.uuid4(),
        user_message_evidence=make_persisted_mutation_evidence(
            session_id=uuid.uuid4(),
            session_revision=make_session_revision(1),
            mutation_id=PersistedMutationId.SEND_USER_MESSAGE,
            caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
        ),
        abort_persist_timeout_seconds=5,
        logger=logging.getLogger(__name__),
        stream_registry=None,
        has_images=False,
        durable_action=None,
        heartbeat=None,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("failure_stage", ["persist", "heartbeat", "both"])
async def test_detached_producer_terminates_consumer_when_cleanup_fails(
    monkeypatch: pytest.MonkeyPatch,
    failure_stage: str,
) -> None:
    async def happy_path(*_: object):
        yield event_from_sse_fixture("chunk")

    async def persist_partial(ctx: StreamContext, state: AssistantStreamState) -> None:
        del ctx, state
        if failure_stage in {"persist", "both"}:
            raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "partial persistence failed")

    async def stop_heartbeat(ctx: StreamContext) -> None:
        del ctx
        if failure_stage in {"heartbeat", "both"}:
            raise RuntimeError("heartbeat stop failed")

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", happy_path)
    monkeypatch.setattr(
        "filomesa.usecase.chat.send_chat_message_streaming_detached.persist_partial_and_resolve_stop",
        persist_partial,
    )
    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming_detached._stop_heartbeat", stop_heartbeat)
    supervisor = RecordingSupervisor()
    ctx = _context()
    state = AssistantStreamState()
    state.content_parts.append("partial")
    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=ctx,
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=state,
        control_frame=None,
    )

    assert await anext(completion) == event_from_sse_fixture("chunk")
    with pytest.raises((AppException, RuntimeError)) as raised:
        await asyncio.wait_for(anext(completion), timeout=1)
    await supervisor.join()

    if failure_stage in {"persist", "both"}:
        assert isinstance(raised.value, AppException)
        assert raised.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION
    else:
        assert isinstance(raised.value, RuntimeError)
        assert str(raised.value) == "heartbeat stop failed"
    with pytest.raises(StopAsyncIteration):
        await anext(completion)


@pytest.mark.asyncio
@pytest.mark.parametrize("terminal_kind", ["cancel", "generator-exit"])
async def test_detached_terminal_transport_persistence_failure_reaches_consumer(
    monkeypatch: pytest.MonkeyPatch,
    terminal_kind: str,
) -> None:
    async def terminal_path(*_: object):
        yield event_from_sse_fixture("chunk")
        if terminal_kind == "cancel":
            raise asyncio.CancelledError()
        raise GeneratorExit

    async def persist_partial(ctx: StreamContext, state: AssistantStreamState) -> None:
        del ctx, state
        raise AppException(DatabaseErrorCode.CONSTRAINT_VIOLATION, "partial persistence failed")

    monkeypatch.setattr("filomesa.usecase.chat.send_chat_message_streaming.stream_happy_path", terminal_path)
    monkeypatch.setattr(
        "filomesa.usecase.chat.send_chat_message_streaming_detached.persist_partial_and_resolve_stop",
        persist_partial,
    )
    supervisor = RecordingSupervisor()
    state = AssistantStreamState()
    state.content_parts.append("partial")
    completion = detached_durable_response_generator(
        supervisor=supervisor,
        ctx=_context(),
        provider=MagicMock(spec=LLMProviderInterface),
        ordered_history=[],
        model_name="model",
        model_reference=make_wire_model_id(),
        params=ChatParams(),
        stream_state=state,
        control_frame=None,
    )

    assert await anext(completion) == event_from_sse_fixture("chunk")
    with pytest.raises(AppException) as raised:
        await asyncio.wait_for(anext(completion), timeout=1)
    await supervisor.join()

    assert raised.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION
    with pytest.raises(StopAsyncIteration):
        await anext(completion)

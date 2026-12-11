"""Resource-count and fatal-handoff wiring for aborted stream partial persistence."""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.durable_action_heartbeat import DurableActionHeartbeat
from filomesa.usecase.chat.stream_abort_persistence import (
    _pending_resource_count,
    persist_aborted_continuation_partial,
    persist_aborted_send_partial,
)
from filomesa.usecase.chat.stream_persistence import AssistantStreamState
from filomesa.usecase.common.persisted_mutation_execution import PersistedAssistantMessageResult
from tests.factories import (
    make_action_fence,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


async def _immediate_timeout(awaitable: Any, *, timeout: float) -> Any:
    inner = asyncio.ensure_future(awaitable)
    await asyncio.sleep(0)
    inner.cancel()
    try:
        await inner
    except asyncio.CancelledError:
        pass
    raise TimeoutError


def _claimed_action() -> DurableActionRecord:
    now = datetime.now(UTC)
    assistant_message_id = uuid.uuid4()
    return DurableActionRecord(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            assistant_message_id=assistant_message_id,
            user_message_id=uuid.uuid4(),
            parent_message_id=None,
        ),
        target_digest="digest",
        assistant_message_id=assistant_message_id,
        base_revision=1,
        opened_revision=2,
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
        state=DurableActionState.CLAIMED,
        claim_deadline=now + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
        lease_deadline=now + timedelta(seconds=30),
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=None,
    )


def _running_heartbeat(uow: StubUnitOfWork) -> DurableActionHeartbeat:
    durable = uow.durable_action
    action = _claimed_action()
    durable.actions[action.action_id] = action
    heartbeat = DurableActionHeartbeat(uow_factory=lambda: uow, action=action, interval_seconds=60)
    heartbeat.start()
    return heartbeat


async def _stop_heartbeat(heartbeat: DurableActionHeartbeat) -> None:
    await heartbeat.stop()


def test_pending_resource_count_counts_cleanup_task_alone_without_heartbeat() -> None:
    assert _pending_resource_count(None) == 1


@pytest.mark.asyncio
async def test_pending_resource_count_adds_running_heartbeat_worker() -> None:
    uow = StubUnitOfWork()
    heartbeat = _running_heartbeat(uow)
    await asyncio.sleep(0)

    assert _pending_resource_count(heartbeat) == 2

    await _stop_heartbeat(heartbeat)


@pytest.mark.asyncio
async def test_pending_resource_count_excludes_stopped_heartbeat_worker() -> None:
    uow = StubUnitOfWork()
    heartbeat = _running_heartbeat(uow)
    await asyncio.sleep(0)
    await _stop_heartbeat(heartbeat)

    assert _pending_resource_count(heartbeat) == 1


@pytest.mark.asyncio
async def test_persist_aborted_send_partial_emits_fatal_on_timeout_with_running_heartbeat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)
    uow = StubUnitOfWork()
    heartbeat = _running_heartbeat(uow)
    await asyncio.sleep(0)
    stream_state = AssistantStreamState()
    stream_state.content_parts.append("partial")

    async def never_persist(**_: Any) -> PersistedAssistantMessageResult:
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", _immediate_timeout)

    result = await persist_aborted_send_partial(
        persist_assistant_message=never_persist,
        stream_state=stream_state,
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        parent_message_id=uuid.uuid4(),
        timeout_seconds=1,
        logger=logging.getLogger(__name__),
        expected_revision=1,
        heartbeat=heartbeat,
        resource_supervisor=supervisor,
    )
    await _stop_heartbeat(heartbeat)

    assert result is None
    supervisor.emit_runtime_resource_fatal.assert_called_once()
    cause = supervisor.emit_runtime_resource_fatal.call_args.kwargs["cause"]
    assert "Timed out persisting aborted send stream partial" in cause


@pytest.mark.asyncio
async def test_persist_aborted_send_partial_no_fatal_without_supervisor(monkeypatch: pytest.MonkeyPatch) -> None:
    stream_state = AssistantStreamState()
    stream_state.content_parts.append("partial")

    async def never_persist(**_: Any) -> PersistedAssistantMessageResult:
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", _immediate_timeout)

    result = await persist_aborted_send_partial(
        persist_assistant_message=never_persist,
        stream_state=stream_state,
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        parent_message_id=uuid.uuid4(),
        timeout_seconds=1,
        logger=logging.getLogger(__name__),
        expected_revision=1,
    )

    assert result is None


@pytest.mark.asyncio
async def test_persist_aborted_continuation_partial_emits_fatal_on_timeout_with_running_heartbeat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    supervisor = MagicMock(spec=RuntimeResourceSupervisorInterface)
    uow = StubUnitOfWork()
    heartbeat = _running_heartbeat(uow)
    await asyncio.sleep(0)
    stream_state = AssistantStreamState()
    stream_state.content_parts.append("partial")
    source_message_id = uuid.uuid4()
    source_message = ChatMessage(
        id=source_message_id,
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="source")],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    request = ContinueAssistantMessageUseCaseRequest(
        session_id=uuid.uuid4(),
        source_message_id=source_message_id,
        assistant_message_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        expected_revision=1,
        chat_prompt_config=None,
    )

    async def never_persist(**_: Any) -> Any:
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    monkeypatch.setattr("filomesa.usecase.chat.stream_persistence.asyncio.wait_for", _immediate_timeout)

    result = await persist_aborted_continuation_partial(
        persist_continuation_message=never_persist,
        stream_state=stream_state,
        request=request,
        source_message=source_message,
        assistant_prefix="",
        timeout_seconds=1,
        logger=logging.getLogger(__name__),
        heartbeat=heartbeat,
        resource_supervisor=supervisor,
    )
    await _stop_heartbeat(heartbeat)

    assert result is None
    supervisor.emit_runtime_resource_fatal.assert_called_once()
    cause = supervisor.emit_runtime_resource_fatal.call_args.kwargs["cause"]
    assert "Timed out persisting aborted continuation stream partial" in cause

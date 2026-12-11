"""Additional focused coverage split from the sibling contract test module."""

import asyncio
import uuid
from datetime import timedelta

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import TerminalActionSettlement, TerminalSessionDeleted
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
from filomesa.usecase.chat.stop_persisted_stream import (
    StopPersistedStreamUseCase,
    StopPersistedStreamUseCaseRequest,
)
from tests.factories import (
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.usecase.chat.test_durable_stop import DeletingStopRegistry, FailingStopRegistry, _setup


@pytest.mark.asyncio
async def test_stop_distinguishes_session_deleted_after_durable_request() -> None:
    uow, _durable, action = await _setup(DurableActionState.CLAIMED)
    usecase = StopPersistedStreamUseCase(
        uow,
        DeletingStopRegistry(uow=uow),
        stop_wait=timedelta(seconds=30),
        poll_seconds=0,
    )

    response = await usecase.execute(
        StopPersistedStreamUseCaseRequest(
            session_id=action.session_id,
            assistant_message_id=action.assistant_message_id,
            user_id=action.user_id,
            action_id=action.action_id,
        )
    )

    assert isinstance(response.result, TerminalSessionDeleted)
    assert response.result.session_id == action.session_id


@pytest.mark.asyncio
async def test_stop_distinguishes_initial_stream_not_found_from_deleted_after_request() -> None:
    uow, _durable, action = await _setup(DurableActionState.CLAIMED)
    missing_action_id = uuid.uuid4()
    usecase = StopPersistedStreamUseCase(
        uow,
        InProcessChatStreamRegistry(),
        stop_wait=timedelta(0),
        poll_seconds=0,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            StopPersistedStreamUseCaseRequest(
                session_id=action.session_id,
                assistant_message_id=action.assistant_message_id,
                user_id=action.user_id,
                action_id=missing_action_id,
            )
        )

    assert exc_info.value.error_code == ChatErrorCode.STREAM_NOT_FOUND


@pytest.mark.asyncio
async def test_stop_reraises_non_not_found_registry_failure() -> None:
    uow, _durable, action = await _setup(DurableActionState.CLAIMED)
    usecase = StopPersistedStreamUseCase(
        uow,
        FailingStopRegistry(),
        stop_wait=timedelta(seconds=30),
        poll_seconds=0,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            StopPersistedStreamUseCaseRequest(
                session_id=action.session_id,
                assistant_message_id=action.assistant_message_id,
                user_id=action.user_id,
                action_id=action.action_id,
            )
        )

    assert exc_info.value.error_code == ChatErrorCode.GENERAL


@pytest.mark.asyncio
async def test_terminal_action_returns_durable_settlement_proof() -> None:
    uow, durable, action = await _setup(DurableActionState.CLOSED)
    durable.settlements[action.session_id] = SessionSettlementRecord(
        session_id=action.session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(3),
        settlement_generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=action.fallback_message_id,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    usecase = StopPersistedStreamUseCase(
        uow,
        InProcessChatStreamRegistry(),
        stop_wait=timedelta(0),
        poll_seconds=0,
    )

    response = await usecase.execute(
        StopPersistedStreamUseCaseRequest(
            session_id=action.session_id,
            assistant_message_id=action.assistant_message_id,
            user_id=action.user_id,
            action_id=action.action_id,
        )
    )

    assert isinstance(response.result, TerminalActionSettlement)
    assert response.result.action_kind == DurableActionKind.SEND
    assert response.result.settlement_generation == 2


@pytest.mark.asyncio
async def test_terminal_action_rejects_incomplete_settlement_proof() -> None:
    uow, _durable, action = await _setup(DurableActionState.CLOSED)
    usecase = StopPersistedStreamUseCase(
        uow,
        InProcessChatStreamRegistry(),
        stop_wait=timedelta(0),
        poll_seconds=0,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            StopPersistedStreamUseCaseRequest(
                session_id=action.session_id,
                assistant_message_id=action.assistant_message_id,
                user_id=action.user_id,
                action_id=action.action_id,
            )
        )

    assert exc_info.value.error_code == ChatErrorCode.STREAM_STOP_FAILED


@pytest.mark.asyncio
async def test_caller_cancellation_after_commit_keeps_durable_stop_intent() -> None:
    uow, durable, action = await _setup(DurableActionState.CLAIMED)
    usecase = StopPersistedStreamUseCase(
        uow,
        InProcessChatStreamRegistry(),
        stop_wait=timedelta(seconds=30),
        poll_seconds=0.01,
    )
    task = asyncio.create_task(
        usecase.execute(
            StopPersistedStreamUseCaseRequest(
                session_id=action.session_id,
                assistant_message_id=action.assistant_message_id,
                user_id=action.user_id,
                action_id=action.action_id,
            )
        )
    )
    while durable.actions[action.action_id].state != DurableActionState.STOP_REQUESTED:
        await asyncio.sleep(0)

    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert durable.actions[action.action_id].state == DurableActionState.STOP_REQUESTED

"""Durable cross-instance Stop behavior."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_stream_registry import (
    ChatStreamStopResult,
)
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_contract import (
    SendActionTarget,
    StopPending,
)
from filomesa.domain.value_objects.durable_action_state import (
    DURABLE_ACTION_LEASE_WINDOW,
    DurableActionRecord,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionId,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.services.chat_stream_registry_impl import (
    InProcessChatStreamRegistry,
)
from filomesa.usecase.chat.stop_persisted_stream import (
    StopPersistedStreamUseCase,
    StopPersistedStreamUseCaseRequest,
)
from tests.factories import (
    make_action_fence,
    make_session_revision,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class RejectingStopRegistry(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    calls: int = 0

    def register(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("register is not used by stop use case")

    async def wait_for_cancel_requested(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("wait_for_cancel_requested is not used by stop use case")

    async def request_stop(self, *, session_id: SessionId, assistant_message_id: MessageId) -> ChatStreamStopResult:
        self.calls += 1
        raise AssertionError("stale durable stop must not signal the process-local registry")

    def resolve_stopped(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        result: ChatStreamStopResult,
    ) -> None:
        raise AssertionError("resolve_stopped is not used by stop use case")

    def resolve_failed(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        error: BaseException,
    ) -> None:
        raise AssertionError("resolve_failed is not used by stop use case")

    def resolve_naturally_completed(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("resolve_naturally_completed is not used by stop use case")

    def release(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("release is not used by stop use case")


class DeletingStopRegistry(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    uow: StubUnitOfWork

    def register(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("register is not used by stop use case")

    async def wait_for_cancel_requested(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("wait_for_cancel_requested is not used by stop use case")

    async def request_stop(self, *, session_id: SessionId, assistant_message_id: MessageId) -> ChatStreamStopResult:
        await self.uow.chat_session_command.delete_session(session_id)
        raise AppException(ChatErrorCode.STREAM_NOT_FOUND, "local owner released before stop observation")

    def resolve_stopped(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        result: ChatStreamStopResult,
    ) -> None:
        raise AssertionError("resolve_stopped is not used by stop use case")

    def resolve_failed(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        error: BaseException,
    ) -> None:
        raise AssertionError("resolve_failed is not used by stop use case")

    def resolve_naturally_completed(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("resolve_naturally_completed is not used by stop use case")

    def release(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("release is not used by stop use case")


class RenewingStopRegistry(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    uow: StubUnitOfWork
    response_db_now: datetime

    def register(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("register is not used by stop use case")

    async def wait_for_cancel_requested(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("wait_for_cancel_requested is not used by stop use case")

    async def request_stop(self, *, session_id: SessionId, assistant_message_id: MessageId) -> ChatStreamStopResult:
        durable = self.uow.durable_action
        action = next(iter(durable.actions.values()))
        assert action.claim_owner_id is not None
        assert action.fence is not None
        durable.db_now = self.response_db_now
        renewed = await durable.renew_action(
            action_id=action.action_id,
            owner_id=action.claim_owner_id,
            fence=action.fence,
        )
        assert renewed
        raise AppException(ChatErrorCode.STREAM_NOT_FOUND, "local owner released before stop observation")

    def resolve_stopped(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        result: ChatStreamStopResult,
    ) -> None:
        raise AssertionError("resolve_stopped is not used by stop use case")

    def resolve_failed(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        error: BaseException,
    ) -> None:
        raise AssertionError("resolve_failed is not used by stop use case")

    def resolve_naturally_completed(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("resolve_naturally_completed is not used by stop use case")

    def release(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("release is not used by stop use case")


class FailingStopRegistry(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    def register(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("register is not used by stop use case")

    async def wait_for_cancel_requested(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("wait_for_cancel_requested is not used by stop use case")

    async def request_stop(self, *, session_id: SessionId, assistant_message_id: MessageId) -> ChatStreamStopResult:
        raise AppException(ChatErrorCode.GENERAL, "registry failure")

    def resolve_stopped(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        result: ChatStreamStopResult,
    ) -> None:
        raise AssertionError("resolve_stopped is not used by stop use case")

    def resolve_failed(
        self,
        *,
        session_id: SessionId,
        assistant_message_id: MessageId,
        error: BaseException,
    ) -> None:
        raise AssertionError("resolve_failed is not used by stop use case")

    def resolve_naturally_completed(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("resolve_naturally_completed is not used by stop use case")

    def release(self, *, session_id: SessionId, assistant_message_id: MessageId) -> None:
        raise AssertionError("release is not used by stop use case")


def _action(
    *,
    session_id: SessionId,
    user_id: UserId,
    user_message_id: MessageId,
    assistant_message_id: MessageId,
    state: DurableActionState,
    now: datetime,
) -> DurableActionRecord:
    return DurableActionRecord(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
        target_digest="a" * 64,
        assistant_message_id=assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
        state=state,
        claim_deadline=now + timedelta(seconds=10),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
        lease_deadline=now + timedelta(seconds=30),
        stop_requested_at=now if state == DurableActionState.STOP_REQUESTED else None,
        terminal_result={"status": "persisted"} if state == DurableActionState.CLOSED else None,
        write_epoch_id=None,
    )


async def _setup(state: DurableActionState):
    now = datetime(2026, 7, 23, tzinfo=UTC)
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(ChatSession(id=session_id, user_id=user_id, title="stop", revision=2))
    await uow.chat_message_command.add_session_message(
        session_id,
        ChatMessage(
            id=user_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            parts=[],
        ),
    )
    action = _action(
        session_id=session_id,
        user_id=user_id,
        user_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        state=state,
        now=now,
    )
    durable = uow.durable_action
    durable.db_now = now
    durable.actions[action.action_id] = action
    return uow, durable, action


@pytest.mark.asyncio
async def test_cross_instance_stop_persists_intent_before_returning_pending() -> None:
    uow, durable, action = await _setup(DurableActionState.CLAIMED)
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

    assert isinstance(response.result, StopPending)
    assert durable.actions[action.action_id].state == DurableActionState.STOP_REQUESTED


@pytest.mark.asyncio
async def test_stale_stop_reject_does_not_signal_process_local_registry() -> None:
    uow, durable, action = await _setup(DurableActionState.CLAIMED)
    assert action.lease_deadline is not None
    durable.db_now = action.lease_deadline
    registry = RejectingStopRegistry()
    before = durable.actions[action.action_id]
    usecase = StopPersistedStreamUseCase(
        uow,
        registry,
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

    assert isinstance(response.result, StopPending)
    assert registry.calls == 0
    assert durable.actions[action.action_id] == before


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("deadline_offset", "expected_delay_ms"),
    [
        (timedelta(milliseconds=-1), 0),
        (timedelta(0), 0),
        (timedelta(milliseconds=12), 12),
        (timedelta(milliseconds=12, microseconds=1), 13),
    ],
)
async def test_stop_pending_retry_delay_uses_db_clock_non_negative_ceiling(
    deadline_offset: timedelta,
    expected_delay_ms: int,
) -> None:
    uow, durable, action = await _setup(DurableActionState.STOP_REQUESTED)
    retry_deadline = durable.db_now + deadline_offset
    durable.actions[action.action_id] = action.model_copy(update={"lease_deadline": retry_deadline})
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

    assert isinstance(response.result, StopPending)
    assert response.result.retry_deadline_utc == retry_deadline
    assert response.result.minimum_retry_after_ms == expected_delay_ms


@pytest.mark.asyncio
async def test_stop_pending_uses_latest_db_action_deadline_after_renewal() -> None:
    uow, durable, action = await _setup(DurableActionState.CLAIMED)
    old_retry_deadline = action.lease_deadline
    assert old_retry_deadline is not None
    response_db_now = durable.db_now + timedelta(seconds=1)
    expected_retry_deadline = response_db_now + DURABLE_ACTION_LEASE_WINDOW
    usecase = StopPersistedStreamUseCase(
        uow,
        RenewingStopRegistry(uow=uow, response_db_now=response_db_now),
        stop_wait=timedelta(seconds=1),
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

    assert isinstance(response.result, StopPending)
    assert response.result.retry_deadline_utc == expected_retry_deadline
    assert response.result.retry_deadline_utc != old_retry_deadline
    assert response.result.minimum_retry_after_ms == 30000

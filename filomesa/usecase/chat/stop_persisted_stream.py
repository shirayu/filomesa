"""Durable cross-instance stop orchestration."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta
from math import ceil

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.value_objects.durable_action_contract import (
    StopActionResult,
    StopPending,
    TerminalActionSettlement,
    TerminalSessionDeleted,
)
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState
from filomesa.domain.value_objects.identifiers import ActionId, MessageId, SessionId, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

_STOP_WAIT = timedelta(seconds=5)
_POLL_SECONDS = 0.1  # lint: policy-default-exempt - bounded request-local DB observation cadence


class _PersistedStopRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: DurableActionRecord
    wait_deadline: datetime
    signal_local_owner: bool


class StopPersistedStreamUseCaseRequest(UseCaseRequest):
    session_id: SessionId
    assistant_message_id: MessageId
    user_id: UserId
    action_id: ActionId


class StopPersistedStreamUseCaseResponse(UseCaseResponse):
    result: StopActionResult


class StopPersistedStreamUseCase(BaseUseCase[StopPersistedStreamUseCaseRequest, StopPersistedStreamUseCaseResponse]):
    """Persist stop intent before waiting for any process-local stream."""

    def __init__(
        self,
        uow: UnitOfWorkInterface,
        stream_registry: ChatStreamRegistryInterface,
        *,
        stop_wait: timedelta = _STOP_WAIT,
        poll_seconds: float = _POLL_SECONDS,
    ) -> None:
        self._uow = uow
        self._stream_registry = stream_registry
        self._stop_wait = stop_wait
        self._poll_seconds = poll_seconds

    async def execute(
        self,
        request: StopPersistedStreamUseCaseRequest,
    ) -> StopPersistedStreamUseCaseResponse:
        persisted = await self._persist_request(request)
        if persisted.signal_local_owner:
            await self._signal_local_owner(request, persisted.wait_deadline)
        return StopPersistedStreamUseCaseResponse(
            result=await self._poll_terminal(request, persisted.action, persisted.wait_deadline)
        )

    async def _persist_request(
        self,
        request: StopPersistedStreamUseCaseRequest,
    ) -> _PersistedStopRequest:
        async with self._uow:
            await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
                not_found_message=f"Chat session {request.session_id} not found",
            )
            action = await self._uow.durable_action_query.get_action(request.action_id)
            if not _matches_request(action, request):
                raise AppException(ChatErrorCode.STREAM_NOT_FOUND, "Durable stream action not found")
            assert action is not None
            db_now = await self._uow.durable_action_query.get_db_now()
            signal_local_owner = False
            if action.state in (DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED):
                stopped = await self._uow.durable_action_stop.request_stop(
                    action_id=request.action_id,
                    session_id=request.session_id,
                    user_id=request.user_id,
                    assistant_message_id=request.assistant_message_id,
                )
                if stopped is not None:
                    action = stopped
                    signal_local_owner = True
            await self._uow.commit()
            wait_window = self._stop_wait if signal_local_owner else timedelta(0)
            return _PersistedStopRequest(
                action=action,
                wait_deadline=db_now + wait_window,
                signal_local_owner=signal_local_owner,
            )

    async def _signal_local_owner(
        self,
        request: StopPersistedStreamUseCaseRequest,
        wait_deadline: datetime,
    ) -> None:
        try:
            await asyncio.wait_for(
                self._stream_registry.request_stop(
                    session_id=request.session_id,
                    assistant_message_id=request.assistant_message_id,
                ),
                timeout=max((wait_deadline - await self._db_now()).total_seconds(), 0),
            )
        except TimeoutError:
            return
        except AppException as error:
            if error.error_code != ChatErrorCode.STREAM_NOT_FOUND:
                raise

    async def _poll_terminal(
        self,
        request: StopPersistedStreamUseCaseRequest,
        requested_action: DurableActionRecord,
        wait_deadline: datetime,
    ) -> StopActionResult:
        while True:
            async with self._uow:
                action = await self._uow.durable_action_query.get_action(request.action_id)
                if action is not None and action.state in (
                    DurableActionState.CLOSED,
                    DurableActionState.EXPIRED,
                ):
                    return await self._terminal_result(action)
                session = await self._uow.chat_session_query.get_session_by_id_for_user(
                    request.user_id,
                    request.session_id,
                )
                if session is None:
                    return TerminalSessionDeleted(session_id=request.session_id)
                db_now = await self._uow.durable_action_query.get_db_now()
            if db_now >= wait_deadline:
                current_action = action or requested_action
                retry_deadline = current_action.lease_deadline or current_action.claim_deadline
                return StopPending(
                    action_id=request.action_id,
                    retry_deadline_utc=retry_deadline,
                    minimum_retry_after_ms=_retry_delay_ms(retry_deadline, db_now),
                )
            await asyncio.sleep(self._poll_seconds)

    async def _terminal_result(
        self,
        action: DurableActionRecord,
    ) -> TerminalActionSettlement:
        header = await self._uow.durable_action_query.get_settlement(action.session_id)
        if (
            header is None
            or header.settled_revision is None
            or header.selection_kind is None
            or action.terminal_result is None
        ):
            raise AppException(ChatErrorCode.STREAM_STOP_FAILED, "Terminal settlement proof is incomplete")
        return TerminalActionSettlement(
            action_id=action.action_id,
            action_kind=action.kind,
            session_id=action.session_id,
            revision=header.settled_revision,
            settlement_generation=header.settlement_generation,
            selection_kind=header.selection_kind,
            selected_message_id=header.selected_message_id,
            terminal_result=action.terminal_result,
        )

    async def _db_now(self) -> datetime:
        async with self._uow:
            return await self._uow.durable_action_query.get_db_now()


def _matches_request(
    action: DurableActionRecord | None,
    request: StopPersistedStreamUseCaseRequest,
) -> bool:
    return (
        action is not None
        and action.session_id == request.session_id
        and action.user_id == request.user_id
        and action.assistant_message_id == request.assistant_message_id
    )


def _retry_delay_ms(retry_deadline: datetime, db_now: datetime) -> int:
    return max(0, ceil((retry_deadline - db_now).total_seconds() * 1000))

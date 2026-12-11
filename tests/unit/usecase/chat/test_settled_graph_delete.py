"""Failure-contract tests for settled graph delete orchestration."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.chat_message_command import DeletedMessageGraph
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.settled_graph_delete import stage_settled_graph_delete
from tests.factories import make_session_revision, make_settlement_generation
from tests.unit.stubs.unit_of_work import StubUnitOfWork

NOW = datetime(2026, 1, 1, tzinfo=UTC)
SESSION_ID = uuid.UUID("10000000-0000-0000-0000-000000000001")
USER_ID = uuid.UUID("10000000-0000-0000-0000-000000000002")
ROOT_ID = uuid.UUID("10000000-0000-0000-0000-000000000003")
DESCENDANT_ID = uuid.UUID("10000000-0000-0000-0000-000000000004")


def _session() -> ChatSession:
    return ChatSession(
        id=SESSION_ID,
        user_id=USER_ID,
        revision=make_session_revision(1),
        created_at=NOW,
        last_activity=NOW,
    )


def _message(
    message_id: uuid.UUID | None,
    parent_id: uuid.UUID | None,
    *,
    created_at: datetime | None = NOW,
) -> ChatMessage:
    return ChatMessage(
        id=message_id,
        role=MessageRole.ASSISTANT,
        parts=[],
        session_id=SESSION_ID,
        user_id=USER_ID,
        parent_chat_message_id=parent_id,
        created_at=created_at,
    )


def _settlement(
    *,
    status: RuntimeHistoryStatus = RuntimeHistoryStatus.SETTLED,
    settled_revision: int | None = 1,
    selection_kind: RuntimeSelectionKind | None = RuntimeSelectionKind.SELECTED_LEAF,
) -> SessionSettlementRecord:
    return SessionSettlementRecord(
        session_id=SESSION_ID,
        status=status,
        settled_revision=settled_revision,
        settlement_generation=make_settlement_generation(1),
        selection_kind=selection_kind,
        selected_message_id=DESCENDANT_ID,
        settled_action_id=None,
        updated_at=NOW,
    )


async def _stage(uow: StubUnitOfWork) -> DeletedMessageGraph:
    expected_revision = make_session_revision(1)
    next_revision = make_session_revision(2)
    return await stage_settled_graph_delete(
        uow=uow,
        session=_session(),
        expected_revision=expected_revision,
        next_revision=next_revision,
        root_message_ids=(ROOT_ID,),
    )


@pytest.mark.asyncio
async def test_stage_delete_requires_settlement() -> None:
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await _stage(uow)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Session settlement is missing"
    uow.chat_message_list.list_session_messages_calls.assert_not_called()
    uow.chat_message_command.remove_settled_session_message_graph_calls.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "settlement",
    [
        _settlement(status=RuntimeHistoryStatus.UNSETTLED),
        _settlement(settled_revision=2),
        _settlement(selection_kind=None),
    ],
    ids=["unsettled", "stale-revision", "missing-selection"],
)
async def test_stage_delete_rejects_noncurrent_settlement(
    settlement: SessionSettlementRecord,
) -> None:
    uow = StubUnitOfWork()
    uow.durable_action.settlements[SESSION_ID] = settlement

    with pytest.raises(AppException) as exc_info:
        await _stage(uow)

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    uow.chat_message_list.list_session_messages_calls.assert_not_called()
    uow.chat_message_command.remove_settled_session_message_graph_calls.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "repository_result",
    [
        DeletedMessageGraph(root_message_ids=(DESCENDANT_ID,), descendant_message_ids=(ROOT_ID,)),
        DeletedMessageGraph(root_message_ids=(ROOT_ID,), descendant_message_ids=()),
    ],
    ids=["changed-roots", "changed-complete-set"],
)
async def test_stage_delete_rejects_repository_plan_drift(
    monkeypatch: pytest.MonkeyPatch,
    repository_result: DeletedMessageGraph,
) -> None:
    uow = StubUnitOfWork()
    uow.durable_action.settlements[SESSION_ID] = _settlement()
    await uow.chat_message_command.add_session_message(SESSION_ID, _message(ROOT_ID, None))
    await uow.chat_message_command.add_session_message(SESSION_ID, _message(DESCENDANT_ID, ROOT_ID))

    async def drifted_delete(*args: object, **kwargs: object) -> DeletedMessageGraph:
        uow.chat_message_command.remove_settled_session_message_graph_calls.record(*args, **kwargs)
        return repository_result

    monkeypatch.setattr(uow.chat_message_command, "remove_settled_session_message_graph", drifted_delete)

    with pytest.raises(AppException) as exc_info:
        await _stage(uow)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Settled graph delete plan changed after claim"
    uow.chat_message_command.remove_settled_session_message_graph_calls.assert_called_once()


async def _assert_incomplete_canonical_message_rejected(
    monkeypatch: pytest.MonkeyPatch,
    message: ChatMessage,
    reason: str,
) -> None:
    uow = StubUnitOfWork()
    uow.durable_action.settlements[SESSION_ID] = _settlement()

    async def list_incomplete_messages(*args: object, **kwargs: object) -> list[ChatMessage]:
        uow.chat_message_list.list_session_messages_calls.record(*args, **kwargs)
        return [message]

    monkeypatch.setattr(uow.chat_message_list, "list_session_messages", list_incomplete_messages)

    with pytest.raises(AppException) as exc_info:
        await _stage(uow)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == reason
    uow.chat_message_command.remove_settled_session_message_graph_calls.assert_not_called()


@pytest.mark.asyncio
async def test_stage_delete_rejects_canonical_message_without_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _assert_incomplete_canonical_message_rejected(
        monkeypatch,
        _message(None, None),
        "Canonical message is missing its identity",
    )


@pytest.mark.asyncio
async def test_stage_delete_rejects_canonical_message_without_created_at(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _assert_incomplete_canonical_message_rejected(
        monkeypatch,
        _message(ROOT_ID, None, created_at=None),
        "Canonical message is missing its creation time",
    )

"""Additional focused coverage split from the sibling contract test module."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus, RuntimeSelectionKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.workflow_execution_history_models import WorkflowExecutionStepRecord
from filomesa.usecase.chat.get_runtime_history import GetRuntimeHistoryRequest, GetRuntimeHistoryUseCase
from filomesa.usecase.chat.runtime_history_graph import validated_runtime_selection
from tests.factories import (
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_get_runtime_history import _durable, _seed_session


@pytest.mark.asyncio
async def test_snapshot_rejects_a_settlement_bound_to_a_stale_session_revision() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    durable = _durable(uow)
    settlement = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(1),
        settlement_generation=make_settlement_generation(4),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    durable.settlements[session_id] = settlement

    with pytest.raises(AppException, match="revision identity mismatch"):
        await GetRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))


@pytest.mark.asyncio
async def test_snapshot_rejects_a_workflow_history_cursor_that_does_not_advance() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    durable = _durable(uow)
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(4),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    uow.workflow_execution_query.list_execution_logs = AsyncMock(
        spec=uow.workflow_execution_query.list_execution_logs,
        side_effect=[([], "cursor-1"), ([], "cursor-1")],
    )

    with pytest.raises(AppException, match="cursor did not advance"):
        await GetRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))


@pytest.mark.asyncio
async def test_snapshot_rejects_workflow_step_not_owned_by_queried_execution() -> None:
    uow = StubUnitOfWork()
    session_id, user_id = await _seed_session(uow)
    durable = _durable(uow)
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(4),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    orphan_step = WorkflowExecutionStepRecord.model_validate(
        {
            "execution_id": "orphan-execution",
            "step_index": 0,
            "step_type": "step.control.pause_generation",
            "control": "continue",
            "started_at": durable.db_now,
        }
    )
    uow.workflow_execution_query.list_step_records = AsyncMock(
        spec=uow.workflow_execution_query.list_step_records, return_value=[orphan_step]
    )

    with pytest.raises(AppException, match="step has no runtime execution"):
        await GetRuntimeHistoryUseCase(uow).execute(GetRuntimeHistoryRequest(session_id=session_id, user_id=user_id))


def _settlement(
    *,
    selection_kind: RuntimeSelectionKind | None,
    selected_message_id: uuid.UUID | None,
) -> SessionSettlementRecord:
    return SessionSettlementRecord(
        session_id=uuid.uuid4(),
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(1),
        selection_kind=selection_kind,
        selected_message_id=selected_message_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )


def test_runtime_history_graph_rejects_empty_selection_with_non_empty_graph() -> None:
    message = make_text_message(MessageRole.USER, "root", message_id=uuid.uuid4())

    with pytest.raises(AppException, match="non-empty graph") as exc_info:
        validated_runtime_selection(
            _settlement(selection_kind=RuntimeSelectionKind.EMPTY, selected_message_id=None),
            [message],
        )
    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR


def test_runtime_history_graph_rejects_missing_selection_kind() -> None:
    with pytest.raises(AppException, match="has no selection") as exc_info:
        validated_runtime_selection(_settlement(selection_kind=None, selected_message_id=None), [])
    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR


def test_runtime_history_graph_rejects_invalid_duplicate_dangling_and_cyclic_identities() -> None:
    root_id = uuid.uuid4()
    duplicate_a = make_text_message(MessageRole.USER, "a", message_id=root_id)
    duplicate_b = make_text_message(MessageRole.ASSISTANT, "b", message_id=root_id)
    with pytest.raises(AppException, match="invalid message identity") as exc_info:
        validated_runtime_selection(
            _settlement(selection_kind=RuntimeSelectionKind.SELECTED_LEAF, selected_message_id=root_id),
            [duplicate_a, duplicate_b],
        )
    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR

    dangling = make_text_message(MessageRole.ASSISTANT, "dangling", message_id=uuid.uuid4())
    dangling.parent_chat_message_id = uuid.uuid4()
    with pytest.raises(AppException, match="dangling parent") as exc_info:
        validated_runtime_selection(
            _settlement(selection_kind=RuntimeSelectionKind.SELECTED_LEAF, selected_message_id=dangling.id),
            [dangling],
        )
    assert exc_info.value.error_code is ChatErrorCode.INVALID_PARENT_RELATIONSHIP

    cycle_a_id = uuid.uuid4()
    cycle_b_id = uuid.uuid4()
    cycle_a = make_text_message(MessageRole.USER, "a", message_id=cycle_a_id)
    cycle_b = make_text_message(MessageRole.ASSISTANT, "b", message_id=cycle_b_id)
    cycle_a.parent_chat_message_id = cycle_b_id
    cycle_b.parent_chat_message_id = cycle_a_id
    with pytest.raises(AppException, match="contains a cycle") as exc_info:
        validated_runtime_selection(
            _settlement(selection_kind=RuntimeSelectionKind.SELECTED_LEAF, selected_message_id=cycle_b_id),
            [cycle_a, cycle_b],
        )
    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR

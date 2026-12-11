"""Durable action repository helper contract tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import Mock

import pytest
from sqlalchemy import true
from sqlalchemy.engine import Result

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import NewDurableAction, TerminalSettlement
from filomesa.domain.value_objects.durable_action_target import durable_action_target_digest
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.infrastructure.database.durable_runtime_models import DurableChatActionModel
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action_admission import open_durable_action
from filomesa.infrastructure.database.repositories.durable_action_conversion import action_values, to_action_record
from filomesa.infrastructure.database.repositories.durable_action_settlement import (
    finish_durable_action,
    finish_durable_action_after_session_lock,
)
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
    make_validated_async_session,
)


def _result_with_scalar_one_or_none(value: object) -> Result[Any]:
    result = Mock(spec=Result)
    result.scalar_one_or_none.return_value = value
    return result


def _result_with_rowcount(rowcount: int) -> Result[Any]:
    result = Mock(spec=Result)
    result.rowcount = rowcount
    return result


def _target() -> SendActionTarget:
    return SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=uuid.uuid4(),
        parent_message_id=None,
        assistant_message_id=uuid.uuid4(),
    )


def _new_action() -> NewDurableAction:
    target = _target()
    return NewDurableAction(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=target,
        target_digest=durable_action_target_digest(target),
        assistant_message_id=target.assistant_message_id,
        base_revision=make_session_revision(),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )


def _action_model(*, terminal_result: dict[str, Any] | None = None) -> DurableChatActionModel:
    action = _new_action()
    now = datetime.now(UTC)
    return DurableChatActionModel(
        id=action.action_id,
        request_correlation_id=action.request_correlation_id,
        session_id=action.session_id,
        user_id=action.user_id,
        kind=action.kind,
        settlement_effect=action.effect,
        target=action.target.model_dump(mode="json"),
        target_digest=action.target_digest,
        assistant_message_id=action.assistant_message_id,
        base_revision=action.base_revision,
        opened_revision=action.opened_revision,
        fallback_selection_kind=action.fallback_selection_kind,
        fallback_message_id=action.fallback_message_id,
        state=DurableActionState.CLOSED,
        claim_deadline=now - timedelta(seconds=1),
        claim_owner_id=uuid.uuid4(),
        fence=make_action_fence(),
        lease_deadline=now + timedelta(seconds=30),
        stop_requested_at=None,
        terminal_result=terminal_result,
        write_epoch_id=uuid.uuid4(),
    )


def _settlement(action_id: uuid.UUID | None = None) -> TerminalSettlement:
    return TerminalSettlement(
        action_id=action_id if action_id is not None else uuid.uuid4(),
        revision=make_session_revision(2),
        generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.EMPTY,
        selected_message_id=None,
        result={"partial": False},
    )


def test_action_values_rejects_target_digest_mismatch() -> None:
    action = _new_action().model_copy(update={"target_digest": "0" * 64})

    with pytest.raises(ValueError, match="target digest mismatch"):
        action_values(action)


def test_to_action_record_rejects_persisted_target_digest_mismatch() -> None:
    model = _action_model()
    model.target_digest = "0" * 64

    with pytest.raises(AppException) as exc_info:
        to_action_record(model)

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR
    assert "target digest mismatch" in str(exc_info.value)


@pytest.mark.asyncio
async def test_owner_scoped_terminal_action_returns_matching_closed_action() -> None:
    expected_terminal_result = {"status": "complete", "payload": {"items": ["text", 4, 2.5, True, None]}}
    model = _action_model(terminal_result=expected_terminal_result)

    query_result = _result_with_scalar_one_or_none(model)

    class QuerySession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return query_result

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of this query")

    record = await DurableActionRepositoryImpl(
        make_validated_async_session(QuerySession())
    ).get_owner_scoped_terminal_action(
        session_id=model.session_id,
        action_id=model.id,
    )

    assert record.action_id == model.id
    assert record.terminal_result == expected_terminal_result


@pytest.mark.asyncio
async def test_owner_scoped_terminal_action_fails_closed_on_non_terminal_state() -> None:
    model = _action_model(terminal_result=None)
    model.state = DurableActionState.CLAIMED

    query_result = _result_with_scalar_one_or_none(model)

    class QuerySession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return query_result

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of this query")

    with pytest.raises(AppException, match="owner-scoped terminal action"):
        await DurableActionRepositoryImpl(
            make_validated_async_session(QuerySession())
        ).get_owner_scoped_terminal_action(
            session_id=model.session_id,
            action_id=model.id,
        )


@pytest.mark.asyncio
async def test_owner_scoped_terminal_action_fails_closed_when_missing() -> None:
    class QuerySession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return _result_with_scalar_one_or_none(None)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of this query")

    with pytest.raises(AppException, match="owner-scoped terminal action"):
        await DurableActionRepositoryImpl(
            make_validated_async_session(QuerySession())
        ).get_owner_scoped_terminal_action(
            session_id=uuid.uuid4(),
            action_id=uuid.uuid4(),
        )


@pytest.mark.asyncio
async def test_open_durable_action_rejects_settlement_rowcount_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.infrastructure.database.repositories.durable_action_admission as admission

    action = _new_action()

    class SequencedSession:
        calls = 0

        async def execute(self, statement: object) -> Result[Any]:
            del statement
            self.calls += 1
            return _result_with_scalar_one_or_none(_action_model()) if self.calls == 1 else _result_with_rowcount(0)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of admission")

    async def accept_lock(session: object, action: object) -> bool:
        del session, action
        return True

    monkeypatch.setattr(admission, "lock_session_for_action_open", accept_lock)

    async def active_epoch(session: object) -> uuid.UUID:
        del session
        return uuid.uuid4()

    monkeypatch.setattr(admission, "get_active_write_epoch_id", active_epoch)

    with pytest.raises(AppException, match="settlement admission failed"):
        await open_durable_action(make_validated_async_session(SequencedSession()), action)


@pytest.mark.asyncio
async def test_finish_durable_action_after_session_lock_returns_false_without_action_session_id() -> None:
    class MissingSession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return _result_with_scalar_one_or_none(None)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of the missing-action path")

    action_id = uuid.uuid4()
    assert (
        await finish_durable_action_after_session_lock(
            session=make_validated_async_session(MissingSession()),
            action_id=action_id,
            condition=object(),
            state=DurableActionState.CLOSED,
            settlement=_settlement(action_id),
        )
        is False
    )


@pytest.mark.asyncio
async def test_finish_durable_action_rejects_mismatched_command_and_settlement_action_ids() -> None:
    class UnexpectedSession:
        async def execute(self, statement: object) -> Result[Any]:
            raise AssertionError(f"database must not be touched: {statement}")

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of the mismatch path")

    with pytest.raises(AppException, match="action ID does not match"):
        await finish_durable_action_after_session_lock(
            session=make_validated_async_session(UnexpectedSession()),
            action_id=uuid.uuid4(),
            condition=object(),
            state=DurableActionState.CLOSED,
            settlement=_settlement(),
        )


@pytest.mark.asyncio
async def test_finish_durable_action_rejects_mismatched_command_and_settlement_action_ids_after_direct_entry() -> None:
    class UnexpectedSession:
        async def execute(self, statement: object) -> Result[Any]:
            raise AssertionError(f"database must not be touched: {statement}")

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of the mismatch path")

    with pytest.raises(AppException, match="action ID does not match"):
        await finish_durable_action(
            session=make_validated_async_session(UnexpectedSession()),
            action_id=uuid.uuid4(),
            condition=true(),
            state=DurableActionState.CLOSED,
            settlement=_settlement(),
        )


@pytest.mark.asyncio
async def test_finish_durable_action_after_session_lock_returns_false_when_session_lock_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import filomesa.infrastructure.database.repositories.durable_action_settlement as settlement_module

    session_id = uuid.uuid4()

    class ActionSession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return _result_with_scalar_one_or_none(session_id)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of the lock-failure path")

    async def reject_lock(session: object, *, session_id: uuid.UUID) -> bool:
        del session, session_id
        return False

    monkeypatch.setattr(settlement_module, "lock_session_by_id", reject_lock)

    action_id = uuid.uuid4()
    assert (
        await finish_durable_action_after_session_lock(
            session=make_validated_async_session(ActionSession()),
            action_id=action_id,
            condition=object(),
            state=DurableActionState.CLOSED,
            settlement=_settlement(action_id),
        )
        is False
    )


@pytest.mark.asyncio
async def test_finish_durable_action_rejects_settlement_rowcount_drift() -> None:
    session_id = uuid.uuid4()

    class SequencedSession:
        calls = 0

        async def execute(self, statement: object) -> Result[Any]:
            del statement
            self.calls += 1
            return _result_with_scalar_one_or_none(session_id) if self.calls == 1 else _result_with_rowcount(0)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of this operation")

    with pytest.raises(AppException, match="Durable terminal settlement failed"):
        await finish_durable_action(
            session=make_validated_async_session(SequencedSession()),
            action_id=session_id,
            condition=true(),
            state=DurableActionState.CLOSED,
            settlement=_settlement(session_id),
        )

"""Focused durable action fallback selection edge cases."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.usecase.chat.durable_send_admission import _resolve_fallback
from filomesa.usecase.chat.durable_tree_action_admission import admit_tree_stable_action
from tests.factories import (
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.usecase.chat.test_durable_action_binding import _admit, _target


@pytest.mark.asyncio
async def test_tree_stable_admission_rejects_revision_mismatch() -> None:
    uow, session_id, user_id, target, _fallback = await _target(DurableActionKind.CONTINUE)

    with pytest.raises(AppException, match="Session revision changed"):
        await admit_tree_stable_action(
            uow=uow,
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            expected_revision=make_session_revision(3),
            target=target,
        )


@pytest.mark.asyncio
async def test_tree_stable_admission_rejects_settled_header_without_selection() -> None:
    uow, session_id, user_id, target, _fallback = await _target(DurableActionKind.CONTINUE)
    durable = uow.durable_action
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(1),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )

    with pytest.raises(AppException, match="Settled selection is missing"):
        await admit_tree_stable_action(
            uow=uow,
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            expected_revision=make_session_revision(2),
            target=target,
        )


@pytest.mark.asyncio
async def test_tree_stable_admission_requires_canonical_settlement_when_unsettled() -> None:
    uow, session_id, user_id, target, _fallback = await _target(DurableActionKind.CONTINUE)

    with pytest.raises(AppException, match="Canonical settlement is unavailable"):
        await admit_tree_stable_action(
            uow=uow,
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            expected_revision=make_session_revision(2),
            target=target,
        )


@pytest.mark.asyncio
async def test_durable_send_fallback_uses_history_blocking_message() -> None:
    uow, session_id, user_id, target, fallback = await _target(DurableActionKind.SEND)

    selection = await _resolve_fallback(
        uow=uow,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        target=target,
        message_id=fallback,
    )

    assert selection.kind == RuntimeSelectionKind.SELECTED_LEAF
    assert selection.message_id == fallback


@pytest.mark.asyncio
async def test_durable_send_fallback_rejects_settled_header_without_selection() -> None:
    uow, session_id, user_id, target, fallback = await _target(DurableActionKind.CONTINUE)
    durable = uow.durable_action
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(1),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )

    with pytest.raises(AppException, match="Settled selection is missing"):
        await _resolve_fallback(
            uow=uow,
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            target=target,
            message_id=fallback,
        )


@pytest.mark.asyncio
async def test_durable_send_fallback_uses_settled_header_selection() -> None:
    uow, session_id, user_id, target, fallback = await _target(DurableActionKind.CONTINUE)
    durable = uow.durable_action
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(1),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=fallback,
        settled_action_id=None,
        updated_at=durable.db_now,
    )

    selection = await _resolve_fallback(
        uow=uow,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        target=target,
        message_id=uuid.uuid4(),
    )

    assert selection.kind == RuntimeSelectionKind.SELECTED_LEAF
    assert selection.message_id == fallback


@pytest.mark.asyncio
async def test_durable_send_fallback_reuses_existing_canonical_action_when_unsettled() -> None:
    uow, session_id, user_id, target, fallback = await _target(DurableActionKind.CONTINUE)
    correlation_id = uuid.uuid4()
    await _admit(uow, session_id, user_id, target, fallback)
    durable = uow.durable_action
    existing = next(iter(durable.actions.values()))
    durable.actions[existing.action_id] = existing.model_copy(update={"request_correlation_id": correlation_id})

    selection = await _resolve_fallback(
        uow=uow,
        request_correlation_id=correlation_id,
        session_id=session_id,
        user_id=user_id,
        target=target,
        message_id=fallback,
    )

    assert selection.kind == existing.fallback_selection_kind
    assert selection.message_id == existing.fallback_message_id


@pytest.mark.asyncio
async def test_durable_send_fallback_requires_canonical_settlement_when_unsettled() -> None:
    uow, session_id, user_id, target, fallback = await _target(DurableActionKind.CONTINUE)

    with pytest.raises(AppException, match="Canonical settlement is unavailable"):
        await _resolve_fallback(
            uow=uow,
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            target=target,
            message_id=fallback,
        )

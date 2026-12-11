"""Bidirectional real-DB proof for the action-kind x terminal-path cause inventory.

`tests/fixtures/durable_settlement_cause/terminal-path-inventory.json` is the independent
literal expectation of which `DurableActionKind` x terminal-path combinations are valid
durable settlement causes. This module owns the other half of the bidirectional check:
every fixture row must have exactly one real-DB proof case here, and every proof case
must appear in the fixture exactly once. Neither side is derived from the other.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.durable_action_contract import (
    ContinueActionTarget,
    DurableActionTarget,
    EditSubmitActionTarget,
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionRecord,
    NewDurableAction,
    TerminalSettlement,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.chat_models import ChatMessage
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from tests.factories import make_action_fence, make_session_revision, make_settlement_generation
from tests.integration.conftest import build_test_session, create_test_user

_TEST_DECISION_CLOCK_SETTING = "app.durable_action_test_clock"

_FIXTURE_PATH = (
    Path(__file__).resolve().parents[1] / "fixtures" / "durable_settlement_cause" / "terminal-path-inventory.json"
)

_HISTORY_BLOCKING_KINDS = (DurableActionKind.SEND, DurableActionKind.EDIT_SUBMIT, DurableActionKind.RESEND)
_TREE_STABLE_KINDS = (DurableActionKind.REGENERATE, DurableActionKind.CONTINUE)
_ALL_KINDS = (*_HISTORY_BLOCKING_KINDS, *_TREE_STABLE_KINDS)
_TERMINAL_PATHS = ("success", "partial-stop", "fallback", "expiry")


def _load_fixture_rows() -> set[tuple[str, str]]:
    payload = json.loads(_FIXTURE_PATH.read_text())
    rows = payload["rows"]
    identities = {(row["action_kind"], row["terminal_path"]) for row in rows}
    if len(identities) != len(rows):
        raise AssertionError("terminal-path-inventory.json contains duplicate rows")
    return identities


_FIXTURE_ROWS = _load_fixture_rows()
_PRODUCTION_ROWS = {(kind.value, path) for kind in _ALL_KINDS for path in _TERMINAL_PATHS}


def test_fixture_inventory_matches_production_action_kind_population() -> None:
    """The fixture's population of action kinds must match `DurableActionKind` exactly."""
    fixture_kinds = {kind for kind, _ in _FIXTURE_ROWS}
    assert fixture_kinds == {kind.value for kind in DurableActionKind}


def test_fixture_inventory_has_no_unknown_or_missing_combinations() -> None:
    missing = _PRODUCTION_ROWS - _FIXTURE_ROWS
    unknown = _FIXTURE_ROWS - _PRODUCTION_ROWS
    assert not missing, f"fixture is missing production-valid rows: {sorted(missing)}"
    assert not unknown, f"fixture declares rows outside the production-valid population: {sorted(unknown)}"


def _target_for_kind(
    kind: DurableActionKind,
    *,
    user_message_id: uuid.UUID,
    assistant_message_id: uuid.UUID,
) -> DurableActionTarget:
    if kind == DurableActionKind.SEND:
        return SendActionTarget(
            action_kind=kind,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        )
    if kind == DurableActionKind.EDIT_SUBMIT:
        return EditSubmitActionTarget(
            action_kind=kind,
            source_user_message_id=user_message_id,
            edited_user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        )
    if kind == DurableActionKind.RESEND:
        return ResendActionTarget(
            action_kind=kind,
            source_user_message_id=user_message_id,
            resent_user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        )
    if kind == DurableActionKind.REGENERATE:
        return RegenerateActionTarget(
            action_kind=kind,
            source_assistant_message_id=assistant_message_id,
            parent_user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
        )
    return ContinueActionTarget(
        action_kind=kind,
        source_assistant_message_id=assistant_message_id,
        parent_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        delete_source=False,
    )


def _effect_for_kind(kind: DurableActionKind) -> SettlementEffect:
    return SettlementEffect.HISTORY_BLOCKING if kind in _HISTORY_BLOCKING_KINDS else SettlementEffect.TREE_STABLE


async def _claim_action_of_kind(
    db_session: AsyncSession,
    kind: DurableActionKind,
) -> tuple[DurableActionRepositoryImpl, NewDurableAction, DurableActionRecord, uuid.UUID]:
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    await ChatSessionRepositoryImpl(db_session).create_session(
        build_test_session(session_id, user_id, title="settlement cause inventory", created_at=now, last_activity=now)
    )
    db_session.add(
        ChatMessage(
            id=assistant_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            text_content="",
            created_at=now,
        )
    )
    await db_session.flush()
    effect = _effect_for_kind(kind)
    base_revision = 1
    opened_revision = base_revision + 1 if effect == SettlementEffect.HISTORY_BLOCKING else base_revision
    await db_session.execute(
        text("UPDATE chat_sessions SET revision = :revision WHERE id = :session_id"),
        {"revision": opened_revision, "session_id": session_id},
    )
    target = _target_for_kind(kind, user_message_id=user_message_id, assistant_message_id=assistant_message_id)
    action = NewDurableAction(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=kind,
        effect=effect,
        target=target,
        target_digest=hashlib.sha256(
            json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        assistant_message_id=assistant_message_id,
        base_revision=base_revision,
        opened_revision=opened_revision,
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )
    repository = DurableActionRepositoryImpl(db_session)
    opened = await repository.open_action(action)
    assert opened is not None
    owner_id = uuid.uuid4()
    claimed = await repository.claim_action(action_id=action.action_id, owner_id=owner_id)
    assert claimed is not None
    return repository, action, claimed, owner_id


async def _settlement_cause(db_session: AsyncSession, session_id: uuid.UUID) -> tuple[str, Any]:
    row = (
        await db_session.execute(
            text("SELECT status, settled_action_id FROM chat_session_settlements WHERE session_id = :session_id"),
            {"session_id": session_id},
        )
    ).one()
    return (row[0], row[1])


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", _ALL_KINDS)
@pytest.mark.parametrize("terminal_path", _TERMINAL_PATHS)
async def test_terminal_write_sets_exact_cause_for_every_valid_combination(
    db_session: AsyncSession,
    kind: DurableActionKind,
    terminal_path: str,
) -> None:
    assert (kind.value, terminal_path) in _FIXTURE_ROWS, "test case is missing from the independent fixture"

    repository, action, claimed, owner_id = await _claim_action_of_kind(db_session, kind)
    generation = make_settlement_generation(2)

    if terminal_path in ("success", "partial-stop"):
        settlement = TerminalSettlement(
            action_id=action.action_id,
            revision=make_session_revision(action.opened_revision),
            generation=generation,
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=action.assistant_message_id,
            result={"status": "persisted", "partial": terminal_path == "partial-stop"},
        )
        assert await repository.terminalize_action(
            action_id=action.action_id,
            owner_id=owner_id,
            fence=make_action_fence(1),
            opened_revision=action.opened_revision,
            settlement=settlement,
        )
    elif terminal_path == "fallback":
        settlement = TerminalSettlement(
            action_id=action.action_id,
            revision=make_session_revision(action.opened_revision),
            generation=generation,
            selection_kind=action.fallback_selection_kind,
            selected_message_id=action.fallback_message_id,
            result={"status": "stopped", "partial": False},
        )
        assert await repository.terminalize_action(
            action_id=action.action_id,
            owner_id=owner_id,
            fence=make_action_fence(1),
            opened_revision=action.opened_revision,
            settlement=settlement,
        )
    else:
        assert claimed.lease_deadline is not None
        await db_session.execute(
            text(f"SELECT set_config('{_TEST_DECISION_CLOCK_SETTING}', :clock_value, true)"),
            {"clock_value": claimed.lease_deadline.isoformat()},
        )
        settlement = TerminalSettlement(
            action_id=action.action_id,
            revision=make_session_revision(action.opened_revision),
            generation=generation,
            selection_kind=action.fallback_selection_kind,
            selected_message_id=action.fallback_message_id,
            result={"status": "expired", "partial": False},
        )
        assert await repository.expire_action(action_id=action.action_id, settlement=settlement)

    status, settled_action_id = await _settlement_cause(db_session, action.session_id)
    assert status == RuntimeHistoryStatus.SETTLED
    assert settled_action_id == action.action_id

    resolved = await repository.get_owner_scoped_terminal_action(
        session_id=action.session_id,
        action_id=action.action_id,
    )
    assert resolved.action_id == action.action_id
    assert resolved.kind == kind
    assert resolved.terminal_result == settlement.result

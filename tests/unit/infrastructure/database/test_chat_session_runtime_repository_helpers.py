"""Chat session runtime repository helper contract tests."""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from typing import Any
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import Result
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeSelectionKind
from filomesa.domain.value_objects.durable_settlement_contract import SettledGraphSelection
from filomesa.infrastructure.database.repositories import chat_session_helpers
from filomesa.infrastructure.database.repositories.chat_message_delete import ChatMessageDeleteMixin
from filomesa.infrastructure.database.repositories.chat_session_settlement import (
    advance_settled_session_revision,
    initialize_session_runtime_selection,
    settle_session_runtime_graph_mutation,
    settle_session_runtime_leaf,
)
from tests.factories import make_session_revision, make_validated_async_session


def _rowcount_result(rowcount: int) -> Result[Any]:
    result = Mock(spec=Result)
    result.rowcount = rowcount
    return result


@pytest.mark.asyncio
async def test_descendant_lookup_for_empty_roots_is_database_free_empty_mapping() -> None:
    class DeleteRepository(ChatMessageDeleteMixin):
        _db = AsyncSession()

    assert await DeleteRepository()._get_descendant_message_ids_for_roots(uuid.uuid4(), ()) == {}


@pytest.mark.asyncio
async def test_delete_user_sessions_skips_null_session_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    result = Mock(spec=Result)
    result.scalars.return_value.all.return_value = [None, session_id]

    class Session:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return result

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of this operation")

    calls: list[tuple[str, uuid.UUID]] = []

    async def fake_lock(db_session: object, requested_session_id: uuid.UUID) -> None:
        del db_session
        calls.append(("lock", requested_session_id))

    async def fake_delete(db_session: object, requested_session_id: uuid.UUID) -> None:
        del db_session
        calls.append(("delete", requested_session_id))

    monkeypatch.setattr(chat_session_helpers, "lock_session_runtime_delete_cascade", fake_lock)
    monkeypatch.setattr(chat_session_helpers, "delete_session_messages_and_history", fake_delete)

    await chat_session_helpers.delete_user_sessions_and_history(make_validated_async_session(Session()), user_id)

    assert calls == [("lock", session_id), ("delete", session_id)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("operation", "message"),
    [
        (advance_settled_session_revision, "revision synchronization failed"),
        (initialize_session_runtime_selection, "Initial runtime selection synchronization failed"),
        (settle_session_runtime_leaf, "Runtime selection settlement synchronization failed"),
        (settle_session_runtime_graph_mutation, "Settled graph mutation synchronization failed"),
    ],
)
async def test_settlement_synchronization_rejects_rowcount_drift(
    operation: Callable[..., Awaitable[Any]],
    message: str,
) -> None:
    class DriftResult:
        rowcount = 0

    class DriftSession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return _rowcount_result(DriftResult.rowcount)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not part of this operation")

    session_id = uuid.uuid4()
    selected_message_id = uuid.uuid4()
    kwargs = {"session_id": session_id}
    if operation is advance_settled_session_revision:
        kwargs |= {
            "expected_revision": make_session_revision(1),
            "next_revision": make_session_revision(2),
        }
    elif operation is initialize_session_runtime_selection:
        kwargs |= {"selected_message_id": selected_message_id}
    elif operation is settle_session_runtime_graph_mutation:
        kwargs |= {
            "expected_revision": make_session_revision(1),
            "next_revision": make_session_revision(2),
            "selection": SettledGraphSelection(
                kind=RuntimeSelectionKind.SELECTED_LEAF,
                message_id=selected_message_id,
            ),
        }
    else:
        kwargs |= {
            "expected_revision": make_session_revision(1),
            "next_revision": make_session_revision(2),
            "selected_message_id": selected_message_id,
        }

    with pytest.raises(AppException) as exc_info:
        await operation(make_validated_async_session(DriftSession()), **kwargs)

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR
    assert message in str(exc_info.value)

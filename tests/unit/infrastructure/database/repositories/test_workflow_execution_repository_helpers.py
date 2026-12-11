"""Tests for workflow execution repository helper functions."""

import uuid
from datetime import UTC, datetime
from typing import Any
from unittest.mock import Mock

import pytest
from sqlalchemy.engine import Result
from sqlalchemy.exc import IntegrityError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.value_objects.workflow_definition_models import WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ActionOwnedWorkflowExecutionAppend,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
)
from filomesa.infrastructure.database.repositories.workflow_execution import (
    _decode_cursor,
    _encode_cursor,
    _parse_error_code,
)
from filomesa.infrastructure.database.repositories.workflow_execution_append import append_action_owned_execution
from tests.factories import make_action_fence, make_session_revision, make_validated_async_session


def _result_with_scalar_one_or_none(value: object) -> Result[Any]:
    result = Mock(spec=Result)
    result.scalar_one_or_none.return_value = value
    return result


def test_decode_cursor_roundtrip() -> None:
    started_at = datetime(2026, 1, 1, tzinfo=UTC)
    cursor = _encode_cursor(started_at, "exec-1")

    decoded_started_at, decoded_execution_id = _decode_cursor(cursor)

    assert decoded_started_at == started_at
    assert decoded_execution_id == "exec-1"


def test_decode_cursor_rejects_non_object_payload() -> None:
    with pytest.raises(ValueError, match="invalid workflow execution cursor"):
        _decode_cursor("W10=")  # "[]"


def test_decode_cursor_rejects_invalid_base64_payload() -> None:
    with pytest.raises(ValueError, match="invalid workflow execution cursor"):
        _decode_cursor("%%%")


def test_decode_cursor_rejects_naive_started_at() -> None:
    cursor = _encode_cursor(datetime(2026, 1, 1), "exec-1")

    with pytest.raises(ValueError, match="invalid workflow execution cursor"):
        _decode_cursor(cursor)


def test_decode_cursor_rejects_non_utc_started_at() -> None:
    cursor = _encode_cursor(datetime.fromisoformat("2026-01-01T00:00:00+09:00"), "exec-1")

    with pytest.raises(ValueError, match="invalid workflow execution cursor"):
        _decode_cursor(cursor)


def test_parse_error_code_with_known_and_unknown_values() -> None:
    assert _parse_error_code(ValidationErrorCode.FIELD_INVALID.value) == ValidationErrorCode.FIELD_INVALID
    assert _parse_error_code("UNKNOWN_ERROR_CODE") is None


def _action_append() -> ActionOwnedWorkflowExecutionAppend:
    return ActionOwnedWorkflowExecutionAppend(
        action_id=uuid.uuid4(),
        owner_id=uuid.uuid4(),
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        lease_deadline=datetime(2026, 1, 1, tzinfo=UTC),
        write_epoch_id=uuid.uuid4(),
        execution_record=WorkflowExecutionRecord(
            execution_id="execution-1",
            session_id=uuid.uuid4(),
            run_id="run-1",
            workflow_id=uuid.uuid4(),
            event_id="on_stream_finished",
            trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
            emission_index=0,
            status=WorkflowExecutionStatus.COMPLETED,
            started_at=datetime(2026, 1, 1, tzinfo=UTC),
            ended_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        step_records=[],
    )


@pytest.mark.asyncio
async def test_action_owned_append_returns_false_when_session_lock_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.infrastructure.database.repositories.workflow_execution_append as append_module

    async def reject_lock(session: object, *, session_id: uuid.UUID) -> bool:
        del session, session_id
        return False

    class UnusedSession:
        async def execute(self, statement: object) -> object:
            raise AssertionError(f"action proof should not be checked after lock miss: {statement}")

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction should not be opened after lock miss")

    monkeypatch.setattr(append_module, "lock_session_by_id", reject_lock)

    assert await append_action_owned_execution(make_validated_async_session(UnusedSession()), _action_append()) is False


@pytest.mark.asyncio
async def test_action_owned_append_returns_false_when_action_proof_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import filomesa.infrastructure.database.repositories.workflow_execution_append as append_module

    async def accept_lock(session: object, *, session_id: uuid.UUID) -> bool:
        del session, session_id
        return True

    class MissingActionSession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return _result_with_scalar_one_or_none(None)

        def begin_nested(self) -> object:
            raise AssertionError("nested transaction is not needed for a missing action")

    monkeypatch.setattr(append_module, "lock_session_by_id", accept_lock)

    assert (
        await append_action_owned_execution(make_validated_async_session(MissingActionSession()), _action_append())
        is False
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("duplicate_with_binding", "duplicate_without_binding", "expected"),
    [(True, False, True), (False, True, False)],
)
async def test_action_owned_append_classifies_duplicate_natural_keys_after_integrity_error(
    monkeypatch: pytest.MonkeyPatch,
    duplicate_with_binding: bool,
    duplicate_without_binding: bool,
    expected: bool,
) -> None:
    import filomesa.infrastructure.database.repositories.workflow_execution_append as append_module

    async def accept_lock(session: object, *, session_id: uuid.UUID) -> bool:
        del session, session_id
        return True

    class BrokenNestedTransaction:
        async def __aenter__(self) -> None:
            raise IntegrityError("insert", {}, RuntimeError("duplicate"))

        async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> bool:
            del exc_type, exc, traceback
            return False

    class DuplicateSession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return _result_with_scalar_one_or_none(uuid.uuid4())

        def begin_nested(self) -> BrokenNestedTransaction:
            return BrokenNestedTransaction()

    async def has_binding(session: object, command: object) -> bool:
        del session, command
        return duplicate_with_binding

    async def has_natural(session: object, record: object) -> bool:
        del session, record
        return duplicate_without_binding

    monkeypatch.setattr(append_module, "lock_session_by_id", accept_lock)
    monkeypatch.setattr(append_module, "has_duplicate_natural_key_with_binding", has_binding)
    monkeypatch.setattr(append_module, "has_duplicate_natural_key", has_natural)

    assert (
        await append_action_owned_execution(make_validated_async_session(DuplicateSession()), _action_append())
        is expected
    )


@pytest.mark.asyncio
async def test_action_owned_append_reraises_unclassified_integrity_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only known idempotent duplicate shapes may be converted into append outcomes."""
    import filomesa.infrastructure.database.repositories.workflow_execution_append as append_module

    async def accept_lock(session: object, *, session_id: uuid.UUID) -> bool:
        del session, session_id
        return True

    class BrokenNestedTransaction:
        async def __aenter__(self) -> None:
            raise IntegrityError("insert", {}, RuntimeError("foreign-key"))

        async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> bool:
            del exc_type, exc, traceback
            return False

    class BrokenSession:
        async def execute(self, statement: object) -> Result[Any]:
            del statement
            return _result_with_scalar_one_or_none(uuid.uuid4())

        def begin_nested(self) -> BrokenNestedTransaction:
            return BrokenNestedTransaction()

    async def no_duplicate_with_binding(session: object, command: object) -> bool:
        del session, command
        return False

    async def no_duplicate_natural_key(session: object, record: object) -> bool:
        del session, record
        return False

    monkeypatch.setattr(append_module, "lock_session_by_id", accept_lock)
    monkeypatch.setattr(append_module, "has_duplicate_natural_key_with_binding", no_duplicate_with_binding)
    monkeypatch.setattr(append_module, "has_duplicate_natural_key", no_duplicate_natural_key)

    with pytest.raises(IntegrityError):
        await append_action_owned_execution(make_validated_async_session(BrokenSession()), _action_append())

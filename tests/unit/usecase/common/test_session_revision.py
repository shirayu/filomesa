"""Tests for chat session revision conflict classification."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationId
from filomesa.usecase.common.session_revision import (
    bump_retry_noop_persisted_mutation_revision,
    bump_retry_noop_persisted_mutation_revision_for_durable_action,
    bump_simple_conflict_session_revision,
    classify_session_revision_miss,
    ensure_expected_session_revision,
    ensure_retry_noop_persisted_mutation_revision,
    ensure_simple_conflict_session_revision,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _session(*, session_id: uuid.UUID, user_id: uuid.UUID, revision: int = 1) -> ChatSession:
    return ChatSession(
        id=session_id,
        user_id=user_id,
        title="Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        revision=revision,
    )


def test_ensure_expected_session_revision_reports_current_and_expected_revision() -> None:
    """Stale callers receive a stable conflict code and recovery context."""
    session = _session(session_id=uuid.uuid4(), user_id=uuid.uuid4(), revision=4)

    with pytest.raises(AppException) as exc_info:
        ensure_expected_session_revision(session, expected_revision=3)

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    assert exc_info.value.context == {"current_revision": 4, "expected_revision": 3}


def test_simple_conflict_revision_helper_rejects_retry_noop_policy() -> None:
    """Simple-conflict runtime paths cannot accidentally consume retry/no-op policies."""
    session = _session(session_id=uuid.uuid4(), user_id=uuid.uuid4(), revision=1)

    with pytest.raises(AppException) as exc_info:
        ensure_simple_conflict_session_revision(
            session,
            expected_revision=1,
            mutation_id=PersistedMutationId.SAVE_MESSAGES,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "save_messages is not allowed" in str(exc_info.value)


def test_retry_noop_revision_helper_rejects_simple_conflict_policy() -> None:
    """Retry/no-op revision checks must be bound to a retry/no-op policy id."""
    session = _session(session_id=uuid.uuid4(), user_id=uuid.uuid4(), revision=1)

    with pytest.raises(AppException) as exc_info:
        ensure_retry_noop_persisted_mutation_revision(
            session,
            expected_revision=1,
            mutation_id=PersistedMutationId.DELETE_MESSAGE,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "delete_message is not allowed" in str(exc_info.value)


@pytest.mark.asyncio
async def test_classify_session_revision_miss_reports_missing_session() -> None:
    """A failed conditional mutation against a missing aggregate stays not-found."""
    session_id = uuid.uuid4()

    with pytest.raises(AppException) as exc_info:
        await classify_session_revision_miss(
            StubUnitOfWork(),
            session_id=session_id,
            user_id=uuid.uuid4(),
            expected_revision=1,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


@pytest.mark.asyncio
async def test_classify_session_revision_miss_reports_owner_mismatch() -> None:
    """Owner predicate misses are indistinguishable from missing sessions, not retryable revision conflicts."""
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    await uow.chat_session_command.create_session(_session(session_id=session_id, user_id=uuid.uuid4()))

    with pytest.raises(AppException) as exc_info:
        await classify_session_revision_miss(
            uow,
            session_id=session_id,
            user_id=uuid.uuid4(),
            expected_revision=1,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


@pytest.mark.asyncio
async def test_retry_noop_bump_helper_classifies_failed_conditional_bump() -> None:
    """Policy-aware bump helper owns failed revision predicate classification."""
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    await uow.chat_session_command.create_session(_session(session_id=session_id, user_id=user_id, revision=2))

    with pytest.raises(AppException) as exc_info:
        await bump_retry_noop_persisted_mutation_revision(
            uow,
            session_id=session_id,
            user_id=user_id,
            expected_revision=1,
            mutation_id=PersistedMutationId.SAVE_MESSAGES,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    assert exc_info.value.context == {"current_revision": 2, "expected_revision": 1}


@pytest.mark.asyncio
async def test_retry_noop_durable_action_bump_returns_claimed_session_revision() -> None:
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    action_id = uuid.uuid4()
    await uow.chat_session_command.create_session(_session(session_id=session_id, user_id=user_id, revision=1))

    bumped = await bump_retry_noop_persisted_mutation_revision_for_durable_action(
        uow,
        session_id=session_id,
        user_id=user_id,
        expected_revision=1,
        action_id=action_id,
        mutation_id=PersistedMutationId.SEND_ASSISTANT_MESSAGE,
    )

    assert bumped.revision == 2
    chat_session_command = uow.chat_session_command
    chat_session_command.bump_session_revision_for_durable_action_calls.assert_called_once_with(
        user_id,
        session_id,
        1,
        action_id,
    )


@pytest.mark.asyncio
async def test_retry_noop_durable_action_bump_classifies_failed_conditional_bump() -> None:
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    await uow.chat_session_command.create_session(_session(session_id=session_id, user_id=user_id, revision=3))

    with pytest.raises(AppException) as exc_info:
        await bump_retry_noop_persisted_mutation_revision_for_durable_action(
            uow,
            session_id=session_id,
            user_id=user_id,
            expected_revision=1,
            action_id=uuid.uuid4(),
            mutation_id=PersistedMutationId.SEND_ASSISTANT_MESSAGE,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    assert exc_info.value.context == {"current_revision": 3, "expected_revision": 1}


@pytest.mark.asyncio
async def test_retry_noop_bump_helper_rejects_simple_conflict_policy() -> None:
    """Normal persisted mutation bump paths cannot consume simple-conflict policy ids."""
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await bump_retry_noop_persisted_mutation_revision(
            uow,
            session_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            expected_revision=1,
            mutation_id=PersistedMutationId.DELETE_MESSAGE,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "delete_message is not allowed" in str(exc_info.value)


@pytest.mark.asyncio
async def test_simple_conflict_bump_helper_classifies_failed_conditional_bump() -> None:
    """Simple-conflict bump helper owns failed revision predicate classification."""
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    await uow.chat_session_command.create_session(_session(session_id=session_id, user_id=user_id, revision=2))

    with pytest.raises(AppException) as exc_info:
        await bump_simple_conflict_session_revision(
            uow,
            session_id=session_id,
            user_id=user_id,
            expected_revision=1,
            mutation_id=PersistedMutationId.DELETE_MESSAGE,
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT
    assert exc_info.value.context == {"current_revision": 2, "expected_revision": 1}


@pytest.mark.asyncio
async def test_simple_conflict_bump_helper_rejects_retry_noop_policy() -> None:
    """Simple-conflict bump paths cannot consume retry/no-op policy ids."""
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await bump_simple_conflict_session_revision(
            uow,
            session_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
            expected_revision=1,
            mutation_id=PersistedMutationId.SAVE_MESSAGES,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "save_messages is not allowed" in str(exc_info.value)

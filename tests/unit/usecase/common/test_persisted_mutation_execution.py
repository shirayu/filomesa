"""Tests for persisted mutation runtime evidence construction."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.usecase.common.persisted_mutation_command_execution import (
    execute_create_only_session_mutation,
)
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationExecutionContext,
    persisted_step_kind_for_runtime,
    require_execution_context,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PERSISTED_MUTATION_POLICY_BY_ID,
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationOperationScope,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedMutationStreamKind,
)


def _session() -> ChatSession:
    return ChatSession(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        revision=2,
    )


def _execution(
    *,
    mutation_id: PersistedMutationId = PersistedMutationId.CREATE_SESSION,
    caller_kind: PersistedMutationCallerKind = PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
    persisted_step_kind: PersistedMutationStepKind = PersistedMutationStepKind.SESSION_CREATE,
    evidence_source: PersistedMutationRevisionBatonSource = PersistedMutationRevisionBatonSource.CREATED_SESSION,
) -> PersistedMutationExecutionContext:
    return PersistedMutationExecutionContext(
        mutation_id=mutation_id,
        caller_kind=caller_kind,
        persisted_step_kind=persisted_step_kind,
        evidence_source=evidence_source,
    )


@pytest.mark.asyncio
async def test_create_executor_returns_policy_bound_success_evidence() -> None:
    """Create success cannot omit caller, step, or evidence-source vocabulary."""
    session = _session()
    command_called = False

    async def command() -> ChatSession:
        nonlocal command_called
        command_called = True
        return session

    result = await execute_create_only_session_mutation(_execution(), command=command)

    assert command_called is True
    assert result.session == session
    assert result.evidence.mutation_id == PersistedMutationId.CREATE_SESSION
    assert result.evidence.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_SAVE_API
    assert result.evidence.persisted_step_kind == PersistedMutationStepKind.SESSION_CREATE
    assert result.evidence.source == PersistedMutationRevisionBatonSource.CREATED_SESSION
    assert result.evidence.session_revision == session.revision
    assert result.evidence.replayed is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("execution", "expected_message"),
    [
        (
            _execution(persisted_step_kind=PersistedMutationStepKind.MESSAGE_SAVE),
            "create_session requires persisted step session_create",
        ),
        (
            _execution(evidence_source=PersistedMutationRevisionBatonSource.UPDATED_SESSION),
            "create_session requires evidence source created_session",
        ),
        (
            _execution(caller_kind=PersistedMutationCallerKind.CHAT_SESSION_IMPORT_API),
            "create_session is not allowed for chat_session_import_api",
        ),
        (
            _execution(
                mutation_id=PersistedMutationId.MAINTENANCE_DELETE_SESSION,
                caller_kind=PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS,
                persisted_step_kind=PersistedMutationStepKind.MAINTENANCE_SESSION_DELETE_CALLER,
                evidence_source=PersistedMutationRevisionBatonSource.NONE,
            ),
            "maintenance_delete_session is not allowed for this persisted mutation executor",
        ),
    ],
)
async def test_create_executor_rejects_mixed_policy_scope(
    execution: PersistedMutationExecutionContext,
    expected_message: str,
) -> None:
    """Executor families fail before invoking commands when policy vocabulary is mixed."""
    command_called = False

    async def command() -> ChatSession:
        nonlocal command_called
        command_called = True
        return _session()

    with pytest.raises(AppException) as exc_info:
        await execute_create_only_session_mutation(execution, command=command)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert expected_message in str(exc_info.value)
    assert command_called is False


def test_abort_partial_step_kind_is_runtime_specific_with_generic_catalog_fallback() -> None:
    """Abort partial evidence reports the concrete stream surface once runtime kind is known."""
    policy = PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.ABORT_PARTIAL]

    assert (
        persisted_step_kind_for_runtime(policy, PersistedMutationStreamKind.SEND)
        == PersistedMutationStepKind.ABORT_SEND_PARTIAL_PERSIST
    )
    assert (
        persisted_step_kind_for_runtime(policy, PersistedMutationStreamKind.CONTINUATION)
        == PersistedMutationStepKind.ABORT_CONTINUATION_PARTIAL_PERSIST
    )
    assert (
        persisted_step_kind_for_runtime(
            policy,
            None,
        )
        == PersistedMutationStepKind.ABORT_PARTIAL_PERSIST
    )


def test_require_execution_context_rejects_stream_kind_outside_policy_allowlist() -> None:
    """A stream mutation with allowed stream kinds rejects a runtime kind outside that allowlist."""
    execution = PersistedMutationExecutionContext(
        mutation_id=PersistedMutationId.ABORT_PARTIAL,
        caller_kind=PersistedMutationCallerKind.CHAT_STREAM_ABORT_ACTION,
        persisted_step_kind=PersistedMutationStepKind.ABORT_PARTIAL_PERSIST,
        evidence_source=PersistedMutationRevisionBatonSource.HISTORY_RECOVERY,
        stream_kind=None,
    )

    with pytest.raises(AppException) as exc_info:
        require_execution_context(
            execution,
            conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
            operation_scope=PersistedMutationOperationScope.PERSISTED_STEP,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "requires an allowed runtime stream kind" in str(exc_info.value)


def test_require_execution_context_rejects_stream_kind_for_non_stream_mutation() -> None:
    """A mutation with no allowed stream kinds must not accept a runtime stream kind at all."""
    execution = PersistedMutationExecutionContext(
        mutation_id=PersistedMutationId.CREATE_SESSION,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        persisted_step_kind=PersistedMutationStepKind.SESSION_CREATE,
        evidence_source=PersistedMutationRevisionBatonSource.CREATED_SESSION,
        stream_kind=PersistedMutationStreamKind.SEND,
    )

    with pytest.raises(AppException) as exc_info:
        require_execution_context(
            execution,
            conflict_policy=PersistedMutationConflictPolicy.CREATE_ONLY,
            operation_scope=PersistedMutationOperationScope.USER_ACTION,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "does not accept a runtime stream kind" in str(exc_info.value)

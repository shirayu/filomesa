"""Retry/no-op persisted message and save mutation executors."""

from collections.abc import Awaitable, Callable, Sequence

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import ActionId, MessageId, SessionRevision
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMessageMutationResult,
    PersistedMutationExecutionContext,
    PersistedSaveMutationResult,
    build_execution_evidence,
    require_execution_context,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationConflictPolicy,
    PersistedMutationOperationScope,
)
from filomesa.usecase.common.session_revision import (
    bump_retry_noop_persisted_mutation_revision,
    bump_retry_noop_persisted_mutation_revision_for_durable_action,
    ensure_retry_noop_persisted_mutation_revision,
    ensure_retry_noop_persisted_mutation_window,
)


def verify_retry_noop_message_replay(
    execution: PersistedMutationExecutionContext,
    *,
    session: ChatSession,
    expected_revision: SessionRevision,
    existing_message: ChatMessage,
    candidate_message: ChatMessage,
    message_id: MessageId,
    payload_identity_provider: Callable[[ChatMessage, ChatMessage], ChatMessage],
    deleted_source_message_id: MessageId | None = None,
) -> PersistedMessageMutationResult:
    """Verify payload identity and retry window before constructing replay evidence."""
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        operation_scope=PersistedMutationOperationScope.PERSISTED_STEP,
    )
    verified_message = payload_identity_provider(existing_message, candidate_message)
    ensure_retry_noop_persisted_mutation_window(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
        stream_kind=execution.stream_kind,
    )
    return PersistedMessageMutationResult(
        message=verified_message,
        session_revision=session.revision,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=session.id,
            session_revision=session.revision,
            message_id=message_id,
            deleted_source_message_id=deleted_source_message_id,
            replayed=True,
        ),
    )


def precheck_retry_noop_message_mutation(
    execution: PersistedMutationExecutionContext,
    *,
    session: ChatSession,
    expected_revision: SessionRevision,
    existing_message: bool,
) -> None:
    """Apply the executor-owned revision precheck before expensive provider work."""
    require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        operation_scope=PersistedMutationOperationScope.PERSISTED_STEP,
    )
    if existing_message:
        ensure_retry_noop_persisted_mutation_window(
            session,
            expected_revision,
            mutation_id=execution.mutation_id,
            stream_kind=execution.stream_kind,
        )
        return
    ensure_retry_noop_persisted_mutation_revision(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
        stream_kind=execution.stream_kind,
    )


async def execute_retry_noop_message_mutation(
    execution: PersistedMutationExecutionContext,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    existing_message: ChatMessage | None,
    candidate_message: ChatMessage,
    message_id: MessageId,
    payload_identity_provider: Callable[[ChatMessage, ChatMessage], ChatMessage],
    command: Callable[[], Awaitable[ChatMessage]],
    deleted_source_message_id: MessageId | None = None,
    durable_action_id: ActionId | None = None,
) -> PersistedMessageMutationResult:
    """Execute normal message persistence or classify an identical retry as a no-op."""
    if existing_message is not None:
        return verify_retry_noop_message_replay(
            execution,
            session=session,
            expected_revision=expected_revision,
            existing_message=existing_message,
            candidate_message=candidate_message,
            message_id=message_id,
            payload_identity_provider=payload_identity_provider,
            deleted_source_message_id=deleted_source_message_id,
        )
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        operation_scope=PersistedMutationOperationScope.PERSISTED_STEP,
    )
    ensure_retry_noop_persisted_mutation_revision(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
        stream_kind=execution.stream_kind,
    )
    persisted_message = await command()
    if durable_action_id is None:
        bumped = await bump_retry_noop_persisted_mutation_revision(
            uow,
            session_id=session.id,
            user_id=session.user_id,
            expected_revision=expected_revision,
            mutation_id=execution.mutation_id,
            stream_kind=execution.stream_kind,
        )
    else:
        bumped = await bump_retry_noop_persisted_mutation_revision_for_durable_action(
            uow,
            session_id=session.id,
            user_id=session.user_id,
            expected_revision=expected_revision,
            action_id=durable_action_id,
            mutation_id=execution.mutation_id,
            stream_kind=execution.stream_kind,
        )
    return PersistedMessageMutationResult(
        message=persisted_message,
        session_revision=bumped.revision,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=bumped.id,
            session_revision=bumped.revision,
            message_id=message_id,
            deleted_source_message_id=deleted_source_message_id,
            replayed=False,
        ),
    )


async def execute_retry_noop_claimed_message_mutation(
    execution: PersistedMutationExecutionContext,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    existing_message: ChatMessage | None,
    candidate_message: ChatMessage,
    message_id: MessageId,
    payload_identity_provider: Callable[[ChatMessage, ChatMessage], ChatMessage],
    command: Callable[[SessionRevision], Awaitable[ChatMessage]],
    deleted_source_message_id: MessageId | None = None,
) -> PersistedMessageMutationResult:
    """Claim revision before a first-write command while preserving retry/no-op."""
    if existing_message is not None:
        return verify_retry_noop_message_replay(
            execution,
            session=session,
            expected_revision=expected_revision,
            existing_message=existing_message,
            candidate_message=candidate_message,
            message_id=message_id,
            payload_identity_provider=payload_identity_provider,
            deleted_source_message_id=deleted_source_message_id,
        )
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        operation_scope=PersistedMutationOperationScope.PERSISTED_STEP,
    )
    ensure_retry_noop_persisted_mutation_revision(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
        stream_kind=execution.stream_kind,
    )
    bumped = await bump_retry_noop_persisted_mutation_revision(
        uow,
        session_id=session.id,
        user_id=session.user_id,
        expected_revision=expected_revision,
        mutation_id=execution.mutation_id,
        stream_kind=execution.stream_kind,
    )
    persisted_message = await command(bumped.revision)
    return PersistedMessageMutationResult(
        message=persisted_message,
        session_revision=bumped.revision,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=bumped.id,
            session_revision=bumped.revision,
            message_id=message_id,
            deleted_source_message_id=deleted_source_message_id,
            replayed=False,
        ),
    )


async def execute_existing_session_save_mutation(
    execution: PersistedMutationExecutionContext,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    existing_message_pairs: Sequence[tuple[ChatMessage, ChatMessage]],
    payload_identity_provider: Callable[[ChatMessage, ChatMessage], ChatMessage],
    command: Callable[[], Awaitable[list[ChatMessage]]],
    has_new_messages: bool,
) -> PersistedSaveMutationResult:
    """Execute the existing-session save behavior matrix under one policy boundary."""
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        operation_scope=PersistedMutationOperationScope.USER_ACTION,
    )
    for existing_message, candidate_message in existing_message_pairs:
        payload_identity_provider(existing_message, candidate_message)
    if not has_new_messages:
        ensure_retry_noop_persisted_mutation_window(
            session,
            expected_revision,
            mutation_id=execution.mutation_id,
            stream_kind=execution.stream_kind,
        )
        return PersistedSaveMutationResult(
            session=session,
            persisted_messages=[],
            evidence=build_execution_evidence(
                execution,
                policy,
                session_id=session.id,
                session_revision=session.revision,
                replayed=True,
            ),
        )
    ensure_retry_noop_persisted_mutation_revision(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
        stream_kind=execution.stream_kind,
    )
    persisted_messages = await command()
    bumped = await bump_retry_noop_persisted_mutation_revision(
        uow,
        session_id=session.id,
        user_id=session.user_id,
        expected_revision=expected_revision,
        mutation_id=execution.mutation_id,
        stream_kind=execution.stream_kind,
    )
    return PersistedSaveMutationResult(
        session=bumped,
        persisted_messages=persisted_messages,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=bumped.id,
            session_revision=bumped.revision,
            replayed=False,
        ),
    )

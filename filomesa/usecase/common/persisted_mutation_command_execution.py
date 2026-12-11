"""Create, simple-conflict, and caller-outcome persisted mutation executors."""

from collections.abc import Awaitable, Callable

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import SessionId, SessionRevision
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationCallerOutcome,
    PersistedMutationCallerOutcomeStatus,
    PersistedMutationExecutionContext,
    PersistedMutationResult,
    PersistedSessionMutationResult,
    build_execution_evidence,
    require_execution_context,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationConflictPolicy,
    PersistedMutationOperationScope,
)
from filomesa.usecase.common.session_revision import (
    bump_simple_conflict_session_revision,
    classify_simple_conflict_session_revision_miss,
    ensure_simple_conflict_session_revision,
)


async def execute_create_only_session_mutation(
    execution: PersistedMutationExecutionContext,
    *,
    command: Callable[[], Awaitable[ChatSession]],
) -> PersistedSessionMutationResult:
    """Execute new aggregate creation with explicit caller and evidence vocabulary."""
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.CREATE_ONLY,
        operation_scope=PersistedMutationOperationScope.USER_ACTION,
    )
    session = await command()
    return PersistedSessionMutationResult(
        session=session,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=session.id,
            session_revision=session.revision,
            replayed=False,
        ),
    )


async def execute_simple_conflict_session_update(
    execution: PersistedMutationExecutionContext,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    command: Callable[[], Awaitable[ChatSession | None]],
) -> PersistedSessionMutationResult:
    """Execute a conditional session update without retry/no-op semantics."""
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.SIMPLE_CONFLICT,
        operation_scope=PersistedMutationOperationScope.USER_ACTION,
    )
    ensure_simple_conflict_session_revision(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
    )
    updated_session = await command()
    if updated_session is None:
        await classify_simple_conflict_session_revision_miss(
            uow,
            session_id=session.id,
            user_id=session.user_id,
            expected_revision=expected_revision,
            mutation_id=execution.mutation_id,
        )
    return PersistedSessionMutationResult(
        session=updated_session,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=updated_session.id,
            session_revision=updated_session.revision,
            replayed=False,
        ),
    )


async def execute_simple_conflict_claimed_mutation[TMutationValue](
    execution: PersistedMutationExecutionContext,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    command: Callable[[SessionRevision], Awaitable[TMutationValue]],
) -> PersistedMutationResult[TMutationValue]:
    """Claim the aggregate revision before executing a graph command."""
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.SIMPLE_CONFLICT,
        operation_scope=PersistedMutationOperationScope.USER_ACTION,
    )
    ensure_simple_conflict_session_revision(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
    )
    bumped = await bump_simple_conflict_session_revision(
        uow,
        session_id=session.id,
        user_id=session.user_id,
        expected_revision=expected_revision,
        mutation_id=execution.mutation_id,
    )
    value = await command(bumped.revision)
    return PersistedMutationResult(
        value=value,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=bumped.id,
            session_revision=bumped.revision,
            replayed=False,
        ),
    )


async def execute_simple_conflict_session_delete(
    execution: PersistedMutationExecutionContext,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    command: Callable[[], Awaitable[bool]],
) -> PersistedMutationResult[bool]:
    """Execute conditional session deletion and preserve the consumed revision as evidence."""
    policy = require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.SIMPLE_CONFLICT,
        operation_scope=PersistedMutationOperationScope.USER_ACTION,
    )
    ensure_simple_conflict_session_revision(
        session,
        expected_revision,
        mutation_id=execution.mutation_id,
    )
    success = await command()
    if not success:
        await classify_simple_conflict_session_revision_miss(
            uow,
            session_id=session.id,
            user_id=session.user_id,
            expected_revision=expected_revision,
            mutation_id=execution.mutation_id,
        )
    return PersistedMutationResult(
        value=success,
        evidence=build_execution_evidence(
            execution,
            policy,
            session_id=session.id,
            session_revision=session.revision,
            replayed=False,
        ),
    )


async def execute_internal_item_outcome_policy(
    execution: PersistedMutationExecutionContext,
    *,
    session_id: SessionId,
    session_revision: SessionRevision,
    command: Callable[[], Awaitable[bool]],
) -> PersistedMutationCallerOutcome:
    """Convert one maintenance caller result without claiming mutation ownership."""
    require_execution_context(
        execution,
        conflict_policy=PersistedMutationConflictPolicy.INTERNAL_ITEM_OUTCOME,
        operation_scope=PersistedMutationOperationScope.CALLER_POLICY,
    )
    status = PersistedMutationCallerOutcomeStatus.ERROR
    try:
        status = (
            PersistedMutationCallerOutcomeStatus.PROCESSED
            if await command()
            else PersistedMutationCallerOutcomeStatus.PROCESSED_WITH_ERROR
        )
    except AppException as exc:
        if exc.error_code == ChatErrorCode.SESSION_NOT_FOUND:
            status = PersistedMutationCallerOutcomeStatus.PROCESSED
    except Exception:
        pass
    return PersistedMutationCallerOutcome(
        mutation_id=execution.mutation_id,
        caller_kind=execution.caller_kind,
        persisted_step_kind=execution.persisted_step_kind,
        evidence_source=execution.evidence_source,
        session_id=session_id,
        session_revision=session_revision,
        status=status,
    )

from typing import NoReturn

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import ActionId, SessionId, SessionRevision, UserId
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationId,
    PersistedMutationStreamKind,
    require_retry_noop_policy_for_stream,
    require_simple_conflict_policy,
)


def ensure_expected_session_revision(session: ChatSession, expected_revision: SessionRevision) -> None:
    """Raise a stable conflict when a caller uses a stale session revision."""
    if session.revision != expected_revision:
        raise AppException(
            ChatErrorCode.SESSION_REVISION_CONFLICT,
            "Chat session has changed; reload before applying this mutation.",
            context={"current_revision": session.revision, "expected_revision": expected_revision},
        )


def ensure_simple_conflict_session_revision(
    session: ChatSession,
    expected_revision: SessionRevision,
    *,
    mutation_id: PersistedMutationId,
) -> None:
    """Raise a stable conflict for mutations that intentionally do not retry/no-op."""
    require_simple_conflict_policy(mutation_id)
    ensure_expected_session_revision(session, expected_revision)


def ensure_single_step_retry_revision_window(session: ChatSession, expected_revision: SessionRevision) -> None:
    """Allow a retry only when no later mutation has advanced the session."""
    if session.revision - expected_revision not in (0, 1):
        raise AppException(
            ChatErrorCode.SESSION_REVISION_CONFLICT,
            "Chat session has changed beyond the retry window; reload before applying this mutation.",
            context={"current_revision": session.revision, "expected_revision": expected_revision},
        )


def ensure_retry_noop_persisted_mutation_revision(
    session: ChatSession,
    expected_revision: SessionRevision,
    *,
    mutation_id: PersistedMutationId,
    stream_kind: PersistedMutationStreamKind | None = None,
) -> None:
    """Raise a stable conflict for first-write retry/no-op mutations."""
    require_retry_noop_policy_for_stream(mutation_id, stream_kind)
    ensure_expected_session_revision(session, expected_revision)


def ensure_retry_noop_persisted_mutation_window(
    session: ChatSession,
    expected_revision: SessionRevision,
    *,
    mutation_id: PersistedMutationId,
    stream_kind: PersistedMutationStreamKind | None = None,
) -> None:
    """Allow a policy-approved retry/no-op only within the single-step retry window."""
    require_retry_noop_policy_for_stream(mutation_id, stream_kind)
    ensure_single_step_retry_revision_window(session, expected_revision)


async def classify_session_revision_miss(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    expected_revision: SessionRevision,
) -> NoReturn:
    """Classify a failed owner+revision predicate as not found (including foreign-owned) or conflict."""
    session = await uow.chat_session_query.get_session_by_id_for_user(user_id, session_id)
    if session is None:
        raise AppException(ChatErrorCode.SESSION_NOT_FOUND, f"Chat session {session_id} not found")
    ensure_expected_session_revision(session, expected_revision)
    raise AppException(ChatErrorCode.GENERAL, "Chat session mutation failed")


async def classify_retry_noop_persisted_mutation_revision_miss(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    expected_revision: SessionRevision,
    mutation_id: PersistedMutationId,
    stream_kind: PersistedMutationStreamKind | None = None,
) -> NoReturn:
    """Classify a failed retry/no-op mutation predicate."""
    require_retry_noop_policy_for_stream(mutation_id, stream_kind)
    await classify_session_revision_miss(
        uow,
        session_id=session_id,
        user_id=user_id,
        expected_revision=expected_revision,
    )


async def bump_retry_noop_persisted_mutation_revision(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    expected_revision: SessionRevision,
    mutation_id: PersistedMutationId,
    stream_kind: PersistedMutationStreamKind | None = None,
) -> ChatSession:
    """Conditionally bump a session revision for a policy-approved retry/no-op mutation."""
    require_retry_noop_policy_for_stream(mutation_id, stream_kind)
    bumped = await uow.chat_session_command.bump_session_revision_for_user(
        user_id,
        session_id,
        expected_revision,
    )
    if bumped is None:
        await classify_retry_noop_persisted_mutation_revision_miss(
            uow,
            session_id=session_id,
            user_id=user_id,
            expected_revision=expected_revision,
            mutation_id=mutation_id,
            stream_kind=stream_kind,
        )
    return bumped


async def bump_retry_noop_persisted_mutation_revision_for_durable_action(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    expected_revision: SessionRevision,
    action_id: ActionId,
    mutation_id: PersistedMutationId,
    stream_kind: PersistedMutationStreamKind | None = None,
) -> ChatSession:
    """Conditionally bump a session revision for a matching durable action mutation."""
    require_retry_noop_policy_for_stream(mutation_id, stream_kind)
    bumped = await uow.chat_session_command.bump_session_revision_for_durable_action(
        user_id,
        session_id,
        expected_revision,
        action_id,
    )
    if bumped is None:
        await classify_retry_noop_persisted_mutation_revision_miss(
            uow,
            session_id=session_id,
            user_id=user_id,
            expected_revision=expected_revision,
            mutation_id=mutation_id,
            stream_kind=stream_kind,
        )
    return bumped


async def classify_simple_conflict_session_revision_miss(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    expected_revision: SessionRevision,
    mutation_id: PersistedMutationId,
) -> NoReturn:
    """Classify a failed simple-conflict mutation predicate."""
    require_simple_conflict_policy(mutation_id)
    await classify_session_revision_miss(
        uow,
        session_id=session_id,
        user_id=user_id,
        expected_revision=expected_revision,
    )


async def bump_simple_conflict_session_revision(
    uow: UnitOfWorkInterface,
    *,
    session_id: SessionId,
    user_id: UserId,
    expected_revision: SessionRevision,
    mutation_id: PersistedMutationId,
) -> ChatSession:
    """Conditionally bump a session revision for a policy-approved simple-conflict mutation."""
    require_simple_conflict_policy(mutation_id)
    bumped = await uow.chat_session_command.bump_session_revision_for_user(
        user_id,
        session_id,
        expected_revision,
    )
    if bumped is None:
        await classify_simple_conflict_session_revision_miss(
            uow,
            session_id=session_id,
            user_id=user_id,
            expected_revision=expected_revision,
            mutation_id=mutation_id,
        )
    return bumped

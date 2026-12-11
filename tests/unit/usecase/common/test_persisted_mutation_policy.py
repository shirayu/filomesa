"""Tests for persisted chat mutation retry/no-op policy ownership."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.common.chat_message_identity import ensure_same_persisted_message_payload
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationExecutionContext,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PERSISTED_MUTATION_POLICIES,
    PERSISTED_MUTATION_POLICY_BY_ID,
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationOperationScope,
    PersistedMutationPayloadIdentityRequirement,
    PersistedMutationRetryWindowKind,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedMutationStreamKind,
    _build_policy_by_id,
    require_retry_noop_policy,
    require_retry_noop_policy_for_stream,
    require_simple_conflict_policy,
)
from filomesa.usecase.common.persisted_mutation_retry_execution import verify_retry_noop_message_replay
from tests.unit.stubs.message_factory import make_text_message

REPO_ROOT = Path(__file__).resolve().parents[4]


def test_persisted_mutation_policy_covers_known_chat_revision_mutations() -> None:
    """Adding a persisted chat mutation requires an explicit retry/conflict policy."""
    assert set(PERSISTED_MUTATION_POLICY_BY_ID) == set(PersistedMutationId)
    assert len(PERSISTED_MUTATION_POLICIES) == len(PersistedMutationId)


def test_retry_noop_policy_requires_payload_identity_and_retry_window() -> None:
    """Retry/no-op is limited to mutations that can prove both required facts."""
    retry_noop_ids = {
        policy.mutation_id
        for policy in PERSISTED_MUTATION_POLICIES
        if policy.conflict_policy == PersistedMutationConflictPolicy.RETRY_NOOP
    }

    assert retry_noop_ids == {
        PersistedMutationId.SAVE_MESSAGES,
        PersistedMutationId.SEND_USER_MESSAGE,
        PersistedMutationId.SEND_ASSISTANT_MESSAGE,
        PersistedMutationId.CONTINUE_ASSISTANT_MESSAGE,
        PersistedMutationId.ABORT_PARTIAL,
    }
    for policy in PERSISTED_MUTATION_POLICIES:
        if policy.conflict_policy == PersistedMutationConflictPolicy.RETRY_NOOP:
            assert policy.retry_window_kind == PersistedMutationRetryWindowKind.SINGLE_STEP
            assert (
                policy.payload_identity_requirement
                == PersistedMutationPayloadIdentityRequirement.SAME_PERSISTED_MESSAGE_PAYLOAD
            )
            assert policy.requires_same_persisted_message_payload


def test_simple_conflict_mutations_do_not_claim_retry_noop_identity() -> None:
    """Title and delete mutations keep simple conflict semantics unless the contract changes."""
    simple_conflict_ids = {
        policy.mutation_id
        for policy in PERSISTED_MUTATION_POLICIES
        if policy.conflict_policy == PersistedMutationConflictPolicy.SIMPLE_CONFLICT
    }

    assert simple_conflict_ids == {
        PersistedMutationId.UPDATE_TITLE,
        PersistedMutationId.DELETE_MESSAGE,
        PersistedMutationId.BRANCH_DELETE,
        PersistedMutationId.DELETE_SESSION,
    }
    for mutation_id in simple_conflict_ids:
        policy = PERSISTED_MUTATION_POLICY_BY_ID[mutation_id]
        assert policy.retry_window_kind == PersistedMutationRetryWindowKind.NONE
        assert not policy.requires_same_persisted_message_payload
        assert require_simple_conflict_policy(mutation_id) == policy


def test_create_and_internal_callers_are_not_existing_session_retry_noops() -> None:
    """Import/create and maintenance cleanup have separate caller policies."""
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.CREATE_SESSION].conflict_policy
        == PersistedMutationConflictPolicy.CREATE_ONLY
    )
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.IMPORT_SESSION].conflict_policy
        == PersistedMutationConflictPolicy.CREATE_ONLY
    )
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.MAINTENANCE_DELETE_SESSION].conflict_policy
        == PersistedMutationConflictPolicy.INTERNAL_ITEM_OUTCOME
    )


def test_policy_uses_backend_observable_adapter_and_action_callers() -> None:
    """Every policy has an independently expected adapter/action provenance."""
    expected_callers = {
        PersistedMutationId.CREATE_SESSION: (PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,),
        PersistedMutationId.SAVE_MESSAGES: (PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,),
        PersistedMutationId.SEND_USER_MESSAGE: (PersistedMutationCallerKind.CHAT_STREAM_SEND_API,),
        PersistedMutationId.SEND_ASSISTANT_MESSAGE: (PersistedMutationCallerKind.CHAT_STREAM_SEND_API,),
        PersistedMutationId.CONTINUE_ASSISTANT_MESSAGE: (PersistedMutationCallerKind.CHAT_STREAM_CONTINUE_API,),
        PersistedMutationId.ABORT_PARTIAL: (PersistedMutationCallerKind.CHAT_STREAM_ABORT_ACTION,),
        PersistedMutationId.UPDATE_TITLE: (PersistedMutationCallerKind.CHAT_SESSION_TITLE_API,),
        PersistedMutationId.DELETE_MESSAGE: (PersistedMutationCallerKind.CHAT_MESSAGE_DELETE_API,),
        PersistedMutationId.BRANCH_DELETE: (PersistedMutationCallerKind.CHAT_BRANCH_DELETE_API,),
        PersistedMutationId.DELETE_SESSION: (
            PersistedMutationCallerKind.CHAT_SESSION_DELETE_API,
            PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS,
        ),
        PersistedMutationId.IMPORT_SESSION: (PersistedMutationCallerKind.CHAT_SESSION_IMPORT_API,),
        PersistedMutationId.MAINTENANCE_DELETE_SESSION: (PersistedMutationCallerKind.MAINTENANCE_CLEANUP_OLD_SESSIONS,),
    }

    assert set(expected_callers) == set(PersistedMutationId)
    assert {
        mutation_id: PERSISTED_MUTATION_POLICY_BY_ID[mutation_id].caller_kinds for mutation_id in PersistedMutationId
    } == expected_callers


def test_retry_noop_runtime_helper_rejects_simple_conflict_policy() -> None:
    """Runtime retry/no-op helpers cannot accidentally consume simple-conflict mutations."""
    assert require_retry_noop_policy(PersistedMutationId.SAVE_MESSAGES).mutation_id == PersistedMutationId.SAVE_MESSAGES

    try:
        require_retry_noop_policy(PersistedMutationId.UPDATE_TITLE)
    except AppException as exc:
        assert exc.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "update_title is not allowed" in str(exc)
    else:  # pragma: no cover - defensive test branch
        raise AssertionError("simple conflict policy was accepted as retry/no-op")


def test_structured_policy_separates_user_actions_and_persisted_steps() -> None:
    """Policy keeps user actions, persisted steps, and caller adapters distinct."""
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.SEND_USER_MESSAGE].operation_scope
        == PersistedMutationOperationScope.PERSISTED_STEP
    )
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.SEND_ASSISTANT_MESSAGE].persisted_step_kind
        == PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST
    )
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.CREATE_SESSION].persisted_step_kind
        == PersistedMutationStepKind.SESSION_CREATE
    )
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.IMPORT_SESSION].persisted_step_kind
        == PersistedMutationStepKind.SESSION_IMPORT_CREATE
    )
    assert (
        PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.MAINTENANCE_DELETE_SESSION].operation_scope
        == PersistedMutationOperationScope.CALLER_POLICY
    )
    assert PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.ABORT_PARTIAL].stream_kinds == (
        PersistedMutationStreamKind.SEND,
        PersistedMutationStreamKind.CONTINUATION,
    )


def test_stream_scoped_retry_policy_requires_runtime_stream_kind() -> None:
    """Stream-scoped policies must validate the concrete runtime stream kind."""
    assert (
        require_retry_noop_policy_for_stream(
            PersistedMutationId.ABORT_PARTIAL,
            PersistedMutationStreamKind.SEND,
        ).mutation_id
        == PersistedMutationId.ABORT_PARTIAL
    )

    try:
        require_retry_noop_policy_for_stream(PersistedMutationId.ABORT_PARTIAL, None)
    except AppException as exc:
        assert exc.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "abort_partial requires a runtime stream kind" in str(exc)
    else:  # pragma: no cover - defensive test branch
        raise AssertionError("stream-scoped policy accepted a missing stream kind")

    try:
        require_retry_noop_policy_for_stream(
            PersistedMutationId.SEND_ASSISTANT_MESSAGE,
            PersistedMutationStreamKind.CONTINUATION,
        )
    except AppException as exc:
        assert exc.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "send_assistant_message is not allowed for continuation streams" in str(exc)
    else:  # pragma: no cover - defensive test branch
        raise AssertionError("non-stream-scoped policy accepted an explicit stream kind")


def test_policy_builder_rejects_duplicate_policy_ids() -> None:
    """The lookup builder fails fast instead of silently keeping the last duplicate."""
    duplicate_policy = PERSISTED_MUTATION_POLICY_BY_ID[PersistedMutationId.SAVE_MESSAGES]
    policies = (*PERSISTED_MUTATION_POLICIES, duplicate_policy)

    try:
        _build_policy_by_id(policies)
    except AppException as exc:
        assert exc.error_code == ServerErrorCode.CONFIGURATION_ERROR
        assert "Duplicate persisted mutation policies: save_messages" in str(exc)
    else:  # pragma: no cover - defensive test branch
        raise AssertionError("duplicate policy id was accepted")


def test_policy_builder_rejects_missing_policy_ids() -> None:
    """Every persisted mutation id must keep an owned policy before startup can proceed."""
    policies = tuple(
        policy
        for policy in PERSISTED_MUTATION_POLICIES
        if policy.mutation_id != PersistedMutationId.MAINTENANCE_DELETE_SESSION
    )

    try:
        _build_policy_by_id(policies)
    except AppException as exc:
        assert exc.error_code == ServerErrorCode.CONFIGURATION_ERROR
        assert "Missing persisted mutation policies: maintenance_delete_session" in str(exc)
    else:  # pragma: no cover - defensive test branch
        raise AssertionError("missing policy id was accepted")


def test_existing_persisted_mutation_entries_are_policy_connected() -> None:
    """Existing persisted chat mutation entries must name their runtime policy IDs."""
    expected_policy_tokens_by_file = {
        "filomesa/usecase/chat/save_chat_messages.py": (
            "execute_create_only_session_mutation",
            "execute_existing_session_save_mutation",
            "PersistedMutationId.CREATE_SESSION",
            "PersistedMutationId.IMPORT_SESSION",
            "PersistedMutationId.SAVE_MESSAGES",
        ),
        "filomesa/usecase/chat/send_chat_message_persistence.py": (
            "PersistedMutationId.SEND_USER_MESSAGE",
            "PersistedMutationId.SEND_ASSISTANT_MESSAGE",
            "PersistedMutationId.ABORT_PARTIAL",
        ),
        "filomesa/usecase/chat/continuation_message_persistence.py": (
            "PersistedMutationId.CONTINUE_ASSISTANT_MESSAGE",
            "PersistedMutationId.ABORT_PARTIAL",
        ),
        "filomesa/usecase/chat/update_chat_session_title.py": (
            "execute_simple_conflict_session_update",
            "PersistedMutationId.UPDATE_TITLE",
        ),
        "filomesa/usecase/chat/delete_chat_message.py": (
            "execute_settled_graph_delete",
            "PersistedMutationId.DELETE_MESSAGE",
        ),
        "filomesa/usecase/chat/delete_chat_messages.py": (
            "execute_settled_graph_delete",
            "PersistedMutationId.BRANCH_DELETE",
        ),
        "filomesa/usecase/chat/delete_chat_session.py": (
            "execute_simple_conflict_session_delete",
            "PersistedMutationId.DELETE_SESSION",
        ),
        "filomesa/presentation/api/chat_session_mutations.py": (
            "RuntimeEndpointId.SESSION_IMPORT",
            "PersistedSessionCreateIntent.IMPORT",
        ),
        "frontend/src/features/chat/import-export/useChatImport.ts": ("importChatSessionApiSessionsImportPost",),
        "filomesa/usecase/maintenance/cleanup_old_sessions.py": (
            "execute_internal_item_outcome_policy",
            "PersistedMutationId.MAINTENANCE_DELETE_SESSION",
        ),
    }

    missing: list[str] = []
    for relative_path, expected_tokens in expected_policy_tokens_by_file.items():
        source = (REPO_ROOT / relative_path).read_text()
        missing.extend(f"{relative_path}: {token}" for token in expected_tokens if token not in source)

    assert missing == []


def test_chat_mutation_entrypoints_do_not_call_low_level_revision_primitives_directly() -> None:
    """Production chat mutation entrypoints must go through policy-aware revision helpers."""
    forbidden_tokens_by_file = {
        "filomesa/usecase/chat/save_chat_messages.py": (
            "ensure_expected_session_revision",
            "ensure_single_step_retry_revision_window",
            "classify_session_revision_miss",
            "bump_session_revision_for_user",
        ),
        "filomesa/usecase/chat/send_chat_message_persistence.py": (
            "ensure_expected_session_revision",
            "ensure_single_step_retry_revision_window",
            "classify_session_revision_miss",
            "bump_session_revision_for_user",
        ),
        "filomesa/usecase/chat/continuation_message_persistence.py": (
            "ensure_expected_session_revision",
            "ensure_single_step_retry_revision_window",
            "classify_session_revision_miss",
            "bump_session_revision_for_user",
        ),
        "filomesa/usecase/chat/delete_chat_message.py": (
            "classify_session_revision_miss",
            "bump_session_revision_for_user",
        ),
    }

    violations: list[str] = []
    for relative_path, forbidden_tokens in forbidden_tokens_by_file.items():
        source = (REPO_ROOT / relative_path).read_text()
        violations.extend(f"{relative_path}: {token}" for token in forbidden_tokens if token in source)

    assert violations == []


def test_retry_runtime_helper_rejects_simple_conflict_mutation_id() -> None:
    """The retry/no-op runtime helper consumes policy ids instead of free-form caller intent."""
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    message_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        revision=2,
    )
    existing_message = make_text_message(
        MessageRole.USER,
        "hello",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    candidate_message = existing_message.model_copy()

    try:
        verify_retry_noop_message_replay(
            PersistedMutationExecutionContext(
                mutation_id=PersistedMutationId.DELETE_MESSAGE,
                caller_kind=PersistedMutationCallerKind.CHAT_MESSAGE_DELETE_API,
                persisted_step_kind=PersistedMutationStepKind.MESSAGE_DELETE,
                evidence_source=PersistedMutationRevisionBatonSource.UPDATED_SESSION,
            ),
            session=session,
            expected_revision=1,
            existing_message=existing_message,
            candidate_message=candidate_message,
            message_id=message_id,
            payload_identity_provider=lambda existing, candidate: ensure_same_persisted_message_payload(
                existing,
                candidate,
                session_id=session_id,
                user_id=user_id,
                message_id=message_id,
                mismatch_message="message_id already exists with a different persisted payload.",
            ),
        )
    except AppException as exc:
        assert exc.error_code == ServerErrorCode.INTERNAL_ERROR
        assert "delete_message is not allowed for this persisted mutation executor" in str(exc)
    else:  # pragma: no cover - defensive test branch
        raise AssertionError("simple conflict mutation id was accepted by retry helper")


def test_retry_runtime_helper_returns_policy_execution_evidence() -> None:
    """A retry/no-op decision carries backend policy evidence with the revision baton."""
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    message_id = uuid.uuid4()
    session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        revision=2,
    )
    existing_message = make_text_message(
        MessageRole.ASSISTANT,
        "hello",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    candidate_message = existing_message.model_copy()

    retry = verify_retry_noop_message_replay(
        PersistedMutationExecutionContext(
            mutation_id=PersistedMutationId.SEND_ASSISTANT_MESSAGE,
            caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
            persisted_step_kind=PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST,
            evidence_source=PersistedMutationRevisionBatonSource.STREAM_METADATA,
        ),
        session=session,
        expected_revision=1,
        existing_message=existing_message,
        candidate_message=candidate_message,
        message_id=message_id,
        payload_identity_provider=lambda existing, candidate: ensure_same_persisted_message_payload(
            existing,
            candidate,
            session_id=session_id,
            user_id=user_id,
            message_id=message_id,
            mismatch_message="message_id already exists with a different persisted payload.",
        ),
    )

    assert retry.session_revision == 2
    assert retry.evidence.mutation_id == PersistedMutationId.SEND_ASSISTANT_MESSAGE
    assert retry.evidence.persisted_step_kind == PersistedMutationStepKind.ASSISTANT_MESSAGE_PERSIST
    assert retry.evidence.source == PersistedMutationRevisionBatonSource.STREAM_METADATA
    assert retry.evidence.caller_kind == PersistedMutationCallerKind.CHAT_STREAM_SEND_API
    assert retry.evidence.message_id == message_id
    assert retry.evidence.session_revision == 2
    assert retry.evidence.replayed is True

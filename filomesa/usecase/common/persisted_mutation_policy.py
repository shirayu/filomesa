from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException


class PersistedMutationId(StrEnum):
    """Closed set of persisted chat-session mutations that affect revision policy."""

    CREATE_SESSION = "create_session"
    SAVE_MESSAGES = "save_messages"
    SEND_USER_MESSAGE = "send_user_message"
    SEND_ASSISTANT_MESSAGE = "send_assistant_message"
    CONTINUE_ASSISTANT_MESSAGE = "continue_assistant_message"
    ABORT_PARTIAL = "abort_partial"
    UPDATE_TITLE = "update_title"
    DELETE_MESSAGE = "delete_message"
    BRANCH_DELETE = "branch_delete"
    DELETE_SESSION = "delete_session"
    IMPORT_SESSION = "import_session"
    MAINTENANCE_DELETE_SESSION = "maintenance_delete_session"


class PersistedMutationConflictPolicy(StrEnum):
    """Backend policy for stale or replayed persisted chat mutations."""

    CREATE_ONLY = "create_only"
    RETRY_NOOP = "retry_noop"
    SIMPLE_CONFLICT = "simple_conflict"
    INTERNAL_ITEM_OUTCOME = "internal_item_outcome"


class PersistedMutationOperationScope(StrEnum):
    """Whether a policy classifies a user action, persisted step, or caller adapter."""

    USER_ACTION = "user_action"
    PERSISTED_STEP = "persisted_step"
    CALLER_POLICY = "caller_policy"


class PersistedMutationStepKind(StrEnum):
    SESSION_CREATE = "session_create"
    SESSION_IMPORT_CREATE = "session_import_create"
    MESSAGE_SAVE = "message_save"
    USER_MESSAGE_PERSIST = "user_message_persist"
    ASSISTANT_MESSAGE_PERSIST = "assistant_message_persist"
    CONTINUATION_MESSAGE_PERSIST = "continuation_message_persist"
    ABORT_PARTIAL_PERSIST = "abort_partial_persist"
    ABORT_SEND_PARTIAL_PERSIST = "abort_send_partial_persist"
    ABORT_CONTINUATION_PARTIAL_PERSIST = "abort_continuation_partial_persist"
    TITLE_UPDATE = "title_update"
    MESSAGE_DELETE = "message_delete"
    BRANCH_DELETE = "branch_delete"
    SESSION_DELETE = "session_delete"
    MAINTENANCE_SESSION_DELETE_CALLER = "maintenance_session_delete_caller"


class PersistedMutationRetryWindowKind(StrEnum):
    """Closed retry-window vocabulary for persisted mutation policies."""

    NONE = "none"
    SINGLE_STEP = "single_step"


class PersistedMutationPayloadIdentityRequirement(StrEnum):
    """How a mutation can prove a replay uses the same persisted payload."""

    NONE = "none"
    SAME_PERSISTED_MESSAGE_PAYLOAD = "same_persisted_message_payload"
    TITLE_ONLY_NOT_RETRY_PROOF = "title_only_not_retry_proof"
    ID_ONLY_NOT_RETRY_PROOF = "id_only_not_retry_proof"
    RETENTION_LISTED_SESSION_REVISION = "retention_listed_session_revision"


class PersistedMutationPayloadMismatchPolicy(StrEnum):
    """Closed payload mismatch behavior for persisted mutation policies."""

    NOT_APPLICABLE = "not_applicable"
    VALIDATION_ERROR = "validation_error"


class PersistedMutationRevisionBatonSource(StrEnum):
    """Where the next canonical session revision comes from for the mutation."""

    NONE = "none"
    CREATED_SESSION = "created_session"
    UPDATED_SESSION = "updated_session"
    EXISTING_SESSION_RETRY = "existing_session_retry"
    STREAM_METADATA = "stream_metadata"
    HISTORY_RECOVERY = "history_recovery"


class PersistedMutationCallerKind(StrEnum):
    """Closed adapter/action caller vocabulary for persisted chat mutations."""

    CHAT_SESSION_SAVE_API = "chat_session_save_api"
    CHAT_SESSION_IMPORT_API = "chat_session_import_api"
    CHAT_STREAM_SEND_API = "chat_stream_send_api"
    CHAT_STREAM_CONTINUE_API = "chat_stream_continue_api"
    CHAT_STREAM_ABORT_ACTION = "chat_stream_abort_action"
    CHAT_SESSION_TITLE_API = "chat_session_title_api"
    CHAT_MESSAGE_DELETE_API = "chat_message_delete_api"
    CHAT_BRANCH_DELETE_API = "chat_branch_delete_api"
    CHAT_SESSION_DELETE_API = "chat_session_delete_api"
    MAINTENANCE_CLEANUP_OLD_SESSIONS = "maintenance_cleanup_old_sessions"


class PersistedMutationStreamKind(StrEnum):
    """Closed stream-kind vocabulary for persisted stream mutation policies."""

    SEND = "send"
    CONTINUATION = "continuation"


class PersistedSessionCreateIntent(StrEnum):
    """Closed request intent vocabulary for new persisted chat sessions."""

    SAVE = "save"
    IMPORT = "import"


class PersistedMutationReconsiderTrigger(StrEnum):
    """Closed vocabulary for changes that require policy review."""

    BACKEND_IDEMPOTENCY_KEY = "backend_idempotency_key"
    EXISTING_SAVE_MUTATES_NON_MESSAGES = "existing_save_mutates_non_messages"
    SEND_USER_SIDE_MUTATION_EXPANDS = "send_user_side_mutation_expands"
    ASSISTANT_FINALIZATION_MUTATES_GRAPH_STATE = "assistant_finalization_mutates_graph_state"
    BRANCH_DELETE_GRAPH_COMMAND = "branch_delete_graph_command"
    DELETE_MESSAGE_IDEMPOTENCY = "delete_message_idempotency"
    BRANCH_DELETE_IDEMPOTENCY = "branch_delete_idempotency"
    ABORT_PARTIAL_MUTATES_SEPARATE_SURFACE = "abort_partial_mutates_separate_surface"
    TITLE_COMMAND_IDEMPOTENCY = "title_command_idempotency"
    DELETE_SESSION_IDEMPOTENCY = "delete_session_idempotency"
    EXISTING_SESSION_IMPORT = "existing_session_import"
    MAINTENANCE_BATCH_ATOMICITY = "maintenance_batch_atomicity"


class PersistedMutationPolicy(BaseModel):
    """Classify one persisted chat mutation's retry and conflict semantics."""

    model_config = ConfigDict(frozen=True)

    mutation_id: PersistedMutationId
    operation_scope: PersistedMutationOperationScope
    persisted_step_kind: PersistedMutationStepKind
    conflict_policy: PersistedMutationConflictPolicy
    retry_window_kind: PersistedMutationRetryWindowKind
    payload_identity_requirement: PersistedMutationPayloadIdentityRequirement
    payload_mismatch_policy: PersistedMutationPayloadMismatchPolicy
    revision_baton_source: PersistedMutationRevisionBatonSource
    caller_kinds: tuple[PersistedMutationCallerKind, ...]
    stream_kinds: tuple[PersistedMutationStreamKind, ...] = ()
    reconsider_triggers: tuple[PersistedMutationReconsiderTrigger, ...]
    payload_identity: str
    retry_window: str
    idempotency: str
    overwrite_tolerance: str
    user_visible_impact: str
    callers: tuple[str, ...]
    recovery_path: str
    reconsider_when: str

    @property
    def requires_same_persisted_message_payload(self) -> bool:
        return (
            self.payload_identity_requirement
            == PersistedMutationPayloadIdentityRequirement.SAME_PERSISTED_MESSAGE_PAYLOAD
        )


from filomesa.usecase.common.persisted_mutation_policy_catalog import PERSISTED_MUTATION_POLICIES  # noqa: E402


def _build_policy_by_id(
    policies: tuple[PersistedMutationPolicy, ...],
) -> dict[PersistedMutationId, PersistedMutationPolicy]:
    """Build the policy lookup while rejecting duplicate or missing policies."""
    by_id: dict[PersistedMutationId, PersistedMutationPolicy] = {}
    duplicates: set[PersistedMutationId] = set()
    for policy in policies:
        if policy.mutation_id in by_id:
            duplicates.add(policy.mutation_id)
        by_id[policy.mutation_id] = policy
    if duplicates:
        duplicate_values = ", ".join(sorted(mutation_id.value for mutation_id in duplicates))
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            f"Duplicate persisted mutation policies: {duplicate_values}",
        )
    missing = set(PersistedMutationId) - set(by_id)
    if missing:
        missing_values = ", ".join(sorted(mutation_id.value for mutation_id in missing))
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            f"Missing persisted mutation policies: {missing_values}",
        )
    return by_id


PERSISTED_MUTATION_POLICY_BY_ID: dict[PersistedMutationId, PersistedMutationPolicy] = _build_policy_by_id(
    PERSISTED_MUTATION_POLICIES
)


def get_persisted_mutation_policy(mutation_id: PersistedMutationId) -> PersistedMutationPolicy:
    """Return the backend-owned persisted mutation policy for a chat mutation."""
    return PERSISTED_MUTATION_POLICY_BY_ID[mutation_id]


def require_retry_noop_policy(mutation_id: PersistedMutationId) -> PersistedMutationPolicy:
    """Return a mutation policy only when retry/no-op is allowed for it."""
    policy = get_persisted_mutation_policy(mutation_id)
    if (
        policy.conflict_policy != PersistedMutationConflictPolicy.RETRY_NOOP
        or policy.retry_window_kind != PersistedMutationRetryWindowKind.SINGLE_STEP
        or not policy.requires_same_persisted_message_payload
    ):
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{mutation_id.value} is not allowed to use persisted retry/no-op",
        )
    return policy


def require_retry_noop_policy_for_stream(
    mutation_id: PersistedMutationId,
    stream_kind: PersistedMutationStreamKind | None,
) -> PersistedMutationPolicy:
    """Return a retry/no-op policy only when the runtime stream kind is allowed."""
    policy = require_retry_noop_policy(mutation_id)
    if policy.stream_kinds and stream_kind is None:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{mutation_id.value} requires a runtime stream kind",
        )
    if stream_kind is not None and stream_kind not in policy.stream_kinds:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{mutation_id.value} is not allowed for {stream_kind.value} streams",
        )
    return policy


def require_simple_conflict_policy(mutation_id: PersistedMutationId) -> PersistedMutationPolicy:
    """Return a mutation policy only when it must use simple conflict semantics."""
    policy = get_persisted_mutation_policy(mutation_id)
    if (
        policy.conflict_policy != PersistedMutationConflictPolicy.SIMPLE_CONFLICT
        or policy.retry_window_kind != PersistedMutationRetryWindowKind.NONE
    ):
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{mutation_id.value} is not allowed to use simple conflict semantics",
        )
    return policy

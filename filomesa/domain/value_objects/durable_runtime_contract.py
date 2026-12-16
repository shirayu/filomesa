"""Closed vocabulary for the durable settlement runtime contract."""

from enum import IntEnum, StrEnum

RUNTIME_CONTRACT_VERSION_HEADER = "X-Runtime-Contract-Version"


class RuntimeContractVersion(IntEnum):
    V1 = 1


RUNTIME_CONTRACT_VERSION = RuntimeContractVersion.V1


def runtime_contract_version_header_value(version: RuntimeContractVersion = RUNTIME_CONTRACT_VERSION) -> str:
    """Return the HTTP header wire value: the decimal string of the numeric version."""
    return str(int(version))


class RuntimeEndpointId(StrEnum):
    ADMIN_USER_DELETE = "admin-user-delete"
    SESSION_CREATE = "session-create"
    SESSION_IMPORT = "session-import"
    SESSION_IMPORT_ZIP = "session-import-zip"
    SESSION_IMPORT_ZIP_TEMPORARY = "session-import-zip-temporary"
    SESSION_REPLACE = "session-replace"
    SESSION_TITLE = "session-title"
    SESSION_DELETE = "session-delete"
    MESSAGE_DELETE = "message-delete"
    BRANCH_DELETE = "branch-delete"
    STREAM_OPEN = "stream-open"
    STREAM_CONTINUE = "stream-continue"
    STREAM_STOP = "stream-stop"
    RUNTIME_HISTORY = "runtime-history"
    RUNTIME_HISTORY_PROBE = "runtime-history-probe"
    WORKFLOW_EXECUTION_APPEND = "workflow-execution-append"
    EXPORT_JOB_CREATE = "export-job-create"
    EXPORT_JOB_LIST = "export-job-list"
    EXPORT_JOB_STATUS = "export-job-status"
    EXPORT_JOB_CANCEL = "export-job-cancel"
    EXPORT_JOB_DELETE = "export-job-delete"


class DurableActionKind(StrEnum):
    SEND = "send"
    EDIT_SUBMIT = "edit-submit"
    RESEND = "resend"
    REGENERATE = "regenerate"
    CONTINUE = "continue"


class SettlementEffect(StrEnum):
    HISTORY_BLOCKING = "history-blocking"
    TREE_STABLE = "tree-stable"


class DurableActionState(StrEnum):
    OPEN = "open"
    CLAIMED = "claimed"
    STOP_REQUESTED = "stop-requested"
    CLOSED = "closed"
    EXPIRED = "expired"


class TerminalSettlementInput(StrEnum):
    ASSISTANT_PERSISTED = "assistant-persisted"
    FALLBACK = "fallback"
    EXPIRY = "expiry"


class TerminalHandoffReason(StrEnum):
    AUTH_REQUIRED = "auth-required"
    SESSION_GONE = "session-gone"
    UPGRADE_REQUIRED = "upgrade-required"
    CONTRACT_FAILURE = "contract-failure"
    TRANSIENT_EXHAUSTED = "transient-exhausted"


class RuntimeHistoryStatus(StrEnum):
    UNSETTLED = "unsettled"
    SETTLED = "settled"


class RuntimeHistorySettledStatus(StrEnum):
    SETTLED = RuntimeHistoryStatus.SETTLED


class RuntimeHistoryUnsettledStatus(StrEnum):
    UNSETTLED = RuntimeHistoryStatus.UNSETTLED


class RuntimeSelectionKind(StrEnum):
    EMPTY = "empty"
    SELECTED_LEAF = "selected-leaf"


class EmptyRuntimeSelectionKind(StrEnum):
    EMPTY = RuntimeSelectionKind.EMPTY


class SelectedLeafRuntimeSelectionKind(StrEnum):
    SELECTED_LEAF = RuntimeSelectionKind.SELECTED_LEAF


class StopResultStatus(StrEnum):
    COMPLETE = "terminal-complete"
    PENDING = "stop-pending"
    SESSION_DELETED = "terminal-session-deleted"


class PresentationOriginKind(StrEnum):
    """Closed vocabulary for why a settled snapshot's data changed.

    This is distinct from the fetch trigger (route/visible/event/probe/...):
    origin is presentation-only causality evidence and must never be used as
    canonical freshness ordering or a mutation-gate authority.
    """

    LOCAL_PROVEN = "local-proven"
    UNKNOWN = "unknown"
    INITIAL = "initial"


class ReconciliationResultKind(StrEnum):
    SETTLED = "settled"
    UNSETTLED = "unsettled"
    TRANSIENT_FAILURE = "transient-failure"
    TERMINAL_HANDOFF = "terminal-handoff"


class CutoverState(StrEnum):
    PLANNED = "planned"
    QUIESCED = "quiesced"
    DRAINED = "drained"
    WRITERS_STOPPED = "writers-stopped"
    BACKED_UP = "backed-up"
    PREFLIGHT_SEALED = "preflight-sealed"
    MIGRATED = "migrated"
    RECOVERY_READY = "recovery-ready"
    CONSUMERS_PUBLISHED = "consumers-published"
    RUNTIME_READY = "runtime-ready"
    TRAFFIC_OPENING = "traffic-opening"
    TRAFFIC_OPEN = "traffic-open"
    TRAFFIC_CLOSING = "traffic-closing"
    TRAFFIC_CLOSE_FAILED = "traffic-close-failed"
    FORWARD_FIX_REQUIRED = "forward-fix-required"
    SUPERSEDED = "superseded"
    COMPLETED = "completed"


class CutoverCommand(StrEnum):
    CONFIRM_QUIESCENCE = "confirm-quiescence"
    CONFIRM_DRAIN = "confirm-drain"
    CONFIRM_WRITERS_STOPPED = "confirm-writers-stopped"
    RECORD_BACKUP = "record-backup"
    SEAL_PREFLIGHT = "seal-preflight"
    EXPIRE_PREFLIGHT = "expire-preflight"
    MIGRATE = "migrate"
    CONFIRM_RECOVERY = "confirm-recovery"
    CONFIRM_CONSUMERS = "confirm-consumers"
    CONFIRM_READINESS = "confirm-readiness"
    BEGIN_OPEN_TRAFFIC = "begin-open-traffic"
    CONFIRM_TRAFFIC_OPEN = "confirm-traffic-open"
    COMPLETE = "complete"
    RECORD_POST_MIGRATION_FAILURE = "record-post-migration-failure"
    BEGIN_CLOSE_TRAFFIC = "begin-close-traffic"
    CONFIRM_TRAFFIC_CLOSED = "confirm-traffic-closed"
    RECORD_TRAFFIC_CLOSE_FAILURE = "record-traffic-close-failure"
    RETRY_CLOSE_TRAFFIC = "retry-close-traffic"
    RECORD_FORWARD_FIX = "record-forward-fix"
    CREATE_SUCCESSOR_CUTOVER = "create-successor-cutover"


class ProcessState(StrEnum):
    CLAIMED = "claimed"
    CONTROL_READY = "control-ready"
    PROVIDER_RUNNING = "provider-running"
    TERMINALIZING = "terminalizing"
    CLEANING = "cleaning"
    FINISHED = "finished"


class ProcessReadyEvent(StrEnum):
    COMMIT_PROOF = "commit-proof"
    LEASE_LOSS = "lease-loss"
    TERMINAL_DB_FAILURE = "terminal-db-failure"
    DURABLE_STOP = "durable-stop"
    CLIENT_DEPARTURE = "client-departure"
    PROVIDER_TERMINAL = "provider-terminal"
    PROVIDER_CHUNK = "provider-chunk"


PROCESS_READY_PRIORITY = tuple(ProcessReadyEvent)


class HeartbeatState(StrEnum):
    NEW = "new"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"


class CleanupOutcomeStatus(StrEnum):
    COMPLETE = "complete"
    FAILURE = "failure"
    TIMEOUT = "timeout"


class SupervisorState(StrEnum):
    NEW = "new"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING_START = "stopping-start"
    STOPPING_CLEAN = "stopping-clean"
    STOPPING_FATAL_START = "stopping-fatal-start"
    STOPPING_FATAL_RUNTIME = "stopping-fatal-runtime"
    STOPPED = "stopped"
    FAILED_START = "failed-start"
    FAILED_RUNTIME = "failed-runtime"


class SupervisorEvent(StrEnum):
    START = "start"
    STOP = "stop"
    STARTUP_SUCCEEDED = "startup-succeeded"
    STARTUP_FAILED = "startup-failed"
    RUNTIME_FATAL = "runtime-fatal"
    SHUTDOWN_COMPLETE = "shutdown-complete"

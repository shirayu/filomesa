"""Common identifier value objects."""

import math
import unicodedata
import uuid
from typing import Annotated, Final

from pydantic import BeforeValidator, Field

from filomesa.domain.errors.codes import ErrorCode, ValidationErrorCode

ApiKeyId = Annotated[uuid.UUID, Field(description="API Key unique identifier")]
UserId = Annotated[uuid.UUID, Field(description="User unique identifier")]
AuthSessionId = Annotated[uuid.UUID, Field(description="Auth session unique identifier")]
RefreshSessionId = Annotated[uuid.UUID, Field(description="Refresh session unique identifier")]
RefreshTokenFamilyId = Annotated[uuid.UUID, Field(description="Refresh token family unique identifier")]
SessionId = Annotated[uuid.UUID, Field(description="Session unique identifier")]
MessageId = Annotated[uuid.UUID, Field(description="Message unique identifier")]
ActionId = Annotated[uuid.UUID, Field(description="Durable chat action unique identifier")]
RequestCorrelationId = Annotated[uuid.UUID, Field(description="Durable request correlation identifier")]
ActionOwnerId = Annotated[uuid.UUID, Field(description="Durable action claim owner identifier")]
WriteEpochId = Annotated[uuid.UUID, Field(description="Runtime write epoch public identifier")]
CutoverId = Annotated[uuid.UUID, Field(description="Runtime cutover unique identifier")]
MediaAssetId = Annotated[uuid.UUID, Field(description="Media asset unique identifier")]
OperationId = Annotated[uuid.UUID, Field(description="Admin operation unique identifier")]
StartupDiagnosticId = Annotated[uuid.UUID, Field(description="Safe startup failure diagnostic identifier")]
ErrorId = Annotated[uuid.UUID, Field(description="Unique error occurrence identifier")]
AuditLogId = Annotated[uuid.UUID, Field(description="Audit log unique identifier")]
ScanRunId = Annotated[uuid.UUID, Field(description="Scan run unique identifier")]
ExportJobId = Annotated[uuid.UUID, Field(description="Whole-account export job identifier")]
OrphanCandidateId = Annotated[str, Field(description="Short-lived orphaned storage candidate identifier", min_length=1)]
PartId = Annotated[uuid.UUID, Field(description="Content part unique identifier")]
WorkflowId = Annotated[uuid.UUID, Field(description="Workflow unique identifier")]
WorkflowEventId = Annotated[str, Field(description="Workflow event identifier", min_length=1)]
ExecutionId = Annotated[str, Field(min_length=1, description="Workflow execution unique identifier")]
WorkflowRunId = Annotated[str, Field(min_length=1, description="Workflow run correlation identifier")]
WorkflowStepId = Annotated[str, Field(min_length=1, description="Workflow step execution correlation identifier")]
WorkflowInteractionId = Annotated[str, Field(min_length=1, description="Workflow interaction correlation identifier")]
WorkflowPresetId = Annotated[
    str,
    Field(
        description="Workflow preset identifier (e.g. 'ui/reply-suggestions')",
        pattern=r"^[a-z0-9_-]+/[a-z0-9_-]+$",
        min_length=3,
    ),
]
ProviderId = Annotated[str, Field(description="Stable provider identifier", min_length=1, max_length=64)]
WireModelId = Annotated[
    str, Field(description="Public model reference, optionally qualified by provider", min_length=1)
]
ProviderModelId = Annotated[str, Field(description="Provider-local opaque model identifier", min_length=1)]
ModelAnnotationKey = Annotated[
    str,
    Field(
        description="Stable user annotation key for a canonical model identity",
        pattern=r"^mk1:[a-z0-9][a-z0-9._-]*:[a-z0-9]{8,32}$",
        min_length=13,
        max_length=160,
    ),
]
ModelMatchKey = Annotated[
    str,
    Field(
        description="Provider migration candidate grouping key; not used as the annotation persistence key",
        pattern=r"^mm1:[a-z0-9][a-z0-9._-]*$",
        min_length=5,
        max_length=160,
    ),
]
ModelLabelId = Annotated[
    str,
    Field(
        description="User-owned model label identifier",
        pattern=r"^ml_[a-zA-Z0-9_-]{6,64}$",
        min_length=9,
        max_length=67,
    ),
]
ModelLabelGroupId = Annotated[
    str,
    Field(
        description="User-owned model label group identifier",
        pattern=r"^mlg_[a-zA-Z0-9_-]{6,64}$",
        min_length=10,
        max_length=68,
    ),
]

# Always a raw byte count (not KB/MB). Human-readable conversion must use base-1024
# (KiB = 1024 B, MiB = 1024 KiB), matching every existing size constant in this codebase.
ByteSize = Annotated[int, Field(ge=0, description="Media size in bytes")]
DurationSeconds = Annotated[int, Field(ge=0, description="Duration in seconds")]
DurationMilliseconds = Annotated[int, Field(ge=0, description="Duration in milliseconds")]
EpochTokenDigest = Annotated[
    str, Field(pattern=r"^[0-9a-f]{64}$", description="SHA-256 hex digest of a runtime write epoch token")
]
ChatImportSourceHash = Annotated[
    str,
    Field(
        pattern=r"^[0-9a-f]{64}$",
        description="SHA-256 hex digest of a normalized portable chat import document, for duplicate-import detection",
    ),
]
SetupClaimGeneration = Annotated[int, Field(ge=1, description="Monotonic setup claim issuance generation")]
RetentionDays = Annotated[int, Field(ge=1, description="Retention period in calendar days")]
TokenCount = Annotated[int, Field(ge=0, description="Token count for chat generation accounting")]
SessionRevision = Annotated[int, Field(ge=1, description="Monotonic optimistic concurrency session revision")]
ComparisonRevision = Annotated[int, Field(ge=1, description="Runtime history comparison revision")]
ActionFence = Annotated[int, Field(ge=1, description="Monotonic durable action claim fence")]
SettlementGeneration = Annotated[int, Field(ge=1, description="Monotonic settlement generation")]
ProcessGeneration = Annotated[int, Field(ge=1, description="Request runtime process generation")]
SupervisorGeneration = Annotated[int, Field(ge=1, description="Mandatory recovery supervisor generation")]
# Runtime cutover ledger identifiers (state/generation/proof identity types) live in
# `runtime_cutover_identifiers.py`, not here, to keep this file under the repository's
# file line-count limit -- import them from that module instead.

# Search-index text derived from ChatMessage.parts (TextPart + TextAttachmentPart joined).
# Not a display value: it can contain attachment text that must never be rendered as the
# message body. Frontend message contracts must expose `parts`-derived display text instead;
# search APIs may expose derived snippets only in search-specific UI.
SearchIndexText = Annotated[str, Field(description="Search-index text derived from message parts")]


def _normalize_text_attachment_filename(value: object) -> str:
    from filomesa.domain.errors.exceptions import AppException

    if not isinstance(value, str):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Text attachment filename must be a string")
    normalized = unicodedata.normalize("NFC", value)
    if normalized.strip() == "":
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Text attachment filename must not be empty")
    if normalized in {".", ".."}:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Text attachment filename must contain a basename")
    if "/" in normalized or "\\" in normalized:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "Text attachment filename must not contain path separators",
        )
    if len(normalized.encode("utf-8")) > 255:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Text attachment filename exceeds 255 UTF-8 bytes")
    if any(unicodedata.category(char) == "Cc" for char in normalized):
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Text attachment filename contains control characters")
    return normalized


TextAttachmentFilename = Annotated[
    str,
    BeforeValidator(_normalize_text_attachment_filename),
    Field(description="Validated inline text attachment filename"),
]

_BYTE_SIZE_UNITS: Final[tuple[str, ...]] = ("B", "KiB", "MiB", "GiB")


def format_byte_size(size: ByteSize) -> str:
    """Sole sanctioned ByteSize -> human-readable conversion. Base-1024 (KiB/MiB), per ByteSize's contract."""
    if size == 0:
        return "0 B"
    magnitude = min(int(math.log(size, 1024)), len(_BYTE_SIZE_UNITS) - 1)
    value = size / (1024**magnitude)
    return f"{value:.1f} {_BYTE_SIZE_UNITS[magnitude]}"


# Stable namespace for deterministic content-part identifiers. Used by
# DB migration and import normalization so that the same (message_id, ordinal)
# always maps to the same PartId, keeping the backfill re-runnable and auditable.
PART_ID_NAMESPACE = uuid.UUID("5f9b8c2e-1a4d-4c7b-9e3f-2d6a8b0c1e5a")


def generate_user_id() -> UserId:
    """Generate a new User ID."""
    return uuid.uuid4()


def generate_auth_session_id() -> AuthSessionId:
    """Generate a new auth session ID."""
    return uuid.uuid4()


def generate_refresh_session_id() -> RefreshSessionId:
    """Generate a new refresh session ID."""
    return uuid.uuid4()


def generate_refresh_token_family_id() -> RefreshTokenFamilyId:
    """Generate a new refresh token family ID."""
    return uuid.uuid4()


def generate_session_id() -> SessionId:
    """Generate a new Session ID using UUID v7 (time-ordered)."""
    return uuid.uuid7()


def generate_message_id() -> MessageId:
    """Generate a new Message ID using UUID v7 (time-ordered)."""
    return uuid.uuid7()


def generate_action_id() -> ActionId:
    """Generate a durable chat action ID."""
    return uuid.uuid7()


def generate_request_correlation_id() -> RequestCorrelationId:
    """Generate a durable request correlation ID."""
    return uuid.uuid7()


def generate_media_asset_id() -> MediaAssetId:
    """Generate a new media asset ID."""
    return uuid.uuid4()


def generate_workflow_id() -> WorkflowId:
    """Generate a new workflow ID."""
    return uuid.uuid4()


def generate_part_id() -> PartId:
    """Generate a new content part ID."""
    return uuid.uuid4()


def generate_deterministic_part_id(message_id: MessageId, ordinal: int) -> PartId:
    """Generate a deterministic content part ID for migration / normalization.

    The same (message_id, ordinal) always yields the same PartId, so backfills
    are re-runnable and auditable.
    """
    return uuid.uuid5(PART_ID_NAMESPACE, f"{message_id}:{ordinal}")


__all__ = [
    "ApiKeyId",
    "ByteSize",
    "DurationSeconds",
    "DurationMilliseconds",
    "EpochTokenDigest",
    "ChatImportSourceHash",
    "SetupClaimGeneration",
    "RetentionDays",
    "TokenCount",
    "SessionRevision",
    "ComparisonRevision",
    "ActionFence",
    "SettlementGeneration",
    "ProcessGeneration",
    "SupervisorGeneration",
    "ExecutionId",
    "WorkflowRunId",
    "WorkflowStepId",
    "WorkflowInteractionId",
    "ErrorCode",
    "format_byte_size",
    "UserId",
    "AuthSessionId",
    "RefreshSessionId",
    "RefreshTokenFamilyId",
    "SessionId",
    "MessageId",
    "ActionId",
    "RequestCorrelationId",
    "ActionOwnerId",
    "WriteEpochId",
    "CutoverId",
    "MediaAssetId",
    "OperationId",
    "ErrorId",
    "AuditLogId",
    "ScanRunId",
    "ExportJobId",
    "OrphanCandidateId",
    "PartId",
    "PART_ID_NAMESPACE",
    "WorkflowId",
    "WorkflowEventId",
    "ProviderId",
    "SearchIndexText",
    "TextAttachmentFilename",
    "ModelAnnotationKey",
    "ModelMatchKey",
    "ModelLabelId",
    "ModelLabelGroupId",
    "WorkflowPresetId",
    "generate_user_id",
    "generate_auth_session_id",
    "generate_refresh_session_id",
    "generate_refresh_token_family_id",
    "generate_session_id",
    "generate_message_id",
    "generate_action_id",
    "generate_request_correlation_id",
    "generate_media_asset_id",
    "generate_workflow_id",
    "generate_part_id",
    "generate_deterministic_part_id",
]

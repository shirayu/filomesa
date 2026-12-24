"""Error codes definition."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.json_types import JsonValue


class WorkflowControl(StrEnum):
    """Workflow control vocabulary for error resolution."""

    CONTINUE = "continue"
    STOP_WORKFLOW = "stop_workflow"
    FAIL = "fail"


class WorkflowFallbackControl(StrEnum):
    """Fallback control vocabulary for step-local error handling."""

    CONTINUE = "continue"
    STOP_WORKFLOW = "stop_workflow"


class WorkflowPolicySource(StrEnum):
    """Source of resolved workflow error behavior."""

    FALLBACK = "fallback"
    ON_ERROR = "on_error"


class WorkflowErrorPolicyInfo(BaseModel):
    """Error policy resolution metadata for workflow step failures."""

    model_config = ConfigDict(frozen=True)

    fallback: WorkflowFallbackControl | None
    on_error: WorkflowControl
    applied: WorkflowControl
    source: WorkflowPolicySource


class ErrorCategory(StrEnum):
    """Error categories for grouping related errors."""

    AUTH = "auth"
    CHAT = "chat"
    DATABASE = "database"
    EXTERNAL = "externalApi"
    MEDIA = "media"
    PROVIDER = "provider"
    VALIDATION = "validation"
    SERVER = "server"
    SETUP = "setup"


class CategorizedErrorCode(StrEnum):
    """Base class for error codes that belong to a specific category."""

    @property
    def category(self) -> ErrorCategory:
        """Return the category for this error type."""
        return ERROR_CODE_CATEGORY[type(self)]


class AuthErrorCode(CategorizedErrorCode):
    """Authentication error codes."""

    INVALID_CREDENTIALS = "error.auth.invalidCredentials"
    USER_INACTIVE = "error.auth.userInactive"
    TOKEN_INVALID = "error.auth.tokenInvalid"
    TOKEN_EXPIRED = "error.auth.tokenExpired"
    TOKEN_MISSING = "error.auth.tokenMissing"
    CSRF_TOKEN_MISSING = "error.auth.csrfTokenMissing"
    CSRF_TOKEN_INVALID = "error.auth.csrfTokenInvalid"
    USER_NOT_FOUND = "error.auth.userNotFound"
    USER_ID_MISSING = "error.auth.userIdMissing"
    LOGIN_RESPONSE_INVALID = "error.auth.loginResponseInvalid"
    LOGIN_SESSION_MISSING = "error.auth.loginSessionMissing"
    SESSION_NOT_FOUND = "error.auth.sessionNotFound"
    PASSWORD_SERVICE_BUSY = "error.auth.passwordServiceBusy"
    LOGIN_THROTTLED = "error.auth.loginThrottled"
    ADMIN_SELF_OPERATION_FORBIDDEN = "error.auth.adminSelfOperationForbidden"

    # API Key related errors
    API_KEY_INVALID = "error.auth.apiKeyInvalid"
    API_KEY_EXPIRED = "error.auth.apiKeyExpired"
    API_KEY_INACTIVE = "error.auth.apiKeyInactive"
    API_KEY_NOT_FOUND = "error.auth.apiKeyNotFound"
    API_KEY_NAME_REQUIRED = "error.auth.apiKeyNameRequired"
    API_KEY_SCOPE_INVALID = "error.auth.apiKeyScopeInvalid"
    API_KEY_LIMIT_EXCEEDED = "error.auth.apiKeyLimitExceeded"


class ChatErrorCode(CategorizedErrorCode):
    """Chat error codes."""

    GENERAL = "error.chat.general"
    CONTEXT_SIZE_EXCEEDED = "error.chat.contextSizeExceeded"
    MODEL_UNAVAILABLE = "error.chat.modelUnavailable"
    INFERENCE_PAUSED = "error.chat.inferencePaused"
    SESSION_NOT_FOUND = "error.chat.sessionNotFound"
    SESSION_REVISION_CONFLICT = "error.chat.sessionRevisionConflict"
    MESSAGE_NOT_FOUND = "error.chat.messageNotFound"
    MESSAGE_DELETE_FAILED = "error.chat.messageDeleteFailed"
    INVALID_PARENT_RELATIONSHIP = "error.chat.invalidParentRelationship"
    CIRCULAR_REFERENCE_DETECTED = "error.chat.circularReferenceDetected"
    SEARCH_QUERY_EMPTY = "error.chat.searchQueryEmpty"
    SEARCH_FAILED = "error.chat.searchFailed"
    IMPORT_INVALID_FORMAT = "error.chat.importInvalidFormat"
    IMPORT_UNSUPPORTED_VERSION = "error.chat.importUnsupportedVersion"
    IMPORT_FILE_TOO_LARGE = "error.chat.importFileTooLarge"
    IMPORT_PARSE_ERROR = "error.chat.importParseError"
    IMPORT_DUPLICATE_ARCHIVE = "error.chat.importDuplicateArchive"
    CANONICAL_HISTORY_REQUIRED = "error.chat.canonicalHistoryRequired"
    STREAM_NOT_FOUND = "error.chat.streamNotFound"
    STREAM_STOP_FAILED = "error.chat.streamStopFailed"
    EXPORT_JOB_ACTIVE_CONFLICT = "error.chat.exportJobActiveConflict"
    EXPORT_JOB_STATE_CONFLICT = "error.chat.exportJobStateConflict"


class DatabaseErrorCode(CategorizedErrorCode):
    """Database error codes."""

    CONNECTION_ERROR = "error.database.connectionError"
    QUERY_ERROR = "error.database.queryError"
    CONSTRAINT_VIOLATION = "error.database.constraintViolation"
    UNIQUE_CONSTRAINT_VIOLATION = "error.database.uniqueConstraintViolation"
    MIGRATION_PRECONDITION_FAILED = "error.database.migrationPreconditionFailed"
    MIGRATION_CONFIRMATION_REQUIRED = "error.database.migrationConfirmationRequired"
    MIGRATION_LOCK_UNAVAILABLE = "error.database.migrationLockUnavailable"
    MIGRATION_AUTHORITY_REQUIRED = "error.database.migrationAuthorityRequired"
    INSTALLATION_INCOMPLETE = "error.database.installationIncomplete"


class ExternalApiErrorCode(CategorizedErrorCode):
    """External API error codes."""

    OPENAI_ERROR = "error.externalApi.openaiError"
    OPENAI_TIMEOUT = "error.externalApi.openaiTimeout"
    OPENAI_STREAM_INTERRUPTED = "error.externalApi.openaiStreamInterrupted"
    OPENAI_RATE_LIMIT = "error.externalApi.openaiRateLimit"
    MODEL_LOAD_ERROR = "error.externalApi.modelLoadError"
    MODEL_UNLOAD_ERROR = "error.externalApi.modelUnloadError"


class ProviderErrorCode(CategorizedErrorCode):
    """Provider error codes."""

    PROVIDER_NOT_FOUND = "error.provider.notFound"
    NO_ACTIVE_PROVIDER = "error.provider.noActiveProvider"
    AMBIGUOUS_MODEL_REFERENCE = "error.provider.ambiguousModelReference"
    MODEL_NOT_FOUND = "error.provider.modelNotFound"
    MODEL_SELECTION_REQUIRED = "error.provider.modelSelectionRequired"
    PROVIDER_INACTIVE = "error.provider.inactive"
    PROVIDER_ALREADY_EXISTS = "error.provider.alreadyExists"
    RESERVED_PROVIDER_ID = "error.provider.reservedId"
    MANAGEMENT_NOT_SUPPORTED = "error.provider.managementNotSupported"
    DRAFT_TEST_TIMEOUT = "error.provider.draftTestTimeout"
    DRAFT_TEST_UNSUPPORTED = "error.provider.draftTestUnsupported"
    DRAFT_TEST_UPSTREAM_UNAVAILABLE = "error.provider.draftTestUpstreamUnavailable"
    DRAFT_TEST_MALFORMED_RESPONSE = "error.provider.draftTestMalformedResponse"
    UPSTREAM_RESPONSE_INVALID = "error.provider.upstreamResponseInvalid"
    REQUEST_OPTIONS_INVALID = "error.provider.requestOptionsInvalid"


class ValidationErrorCode(CategorizedErrorCode):
    """Validation error codes."""

    FIELD_REQUIRED = "error.validation.fieldRequired"
    FIELD_INVALID = "error.validation.fieldInvalid"
    REQUEST_VALIDATION = "error.validation.requestValidation"
    USER_ALREADY_EXISTS = "error.validation.userAlreadyExists"
    EMAIL_ALREADY_EXISTS = "error.validation.emailAlreadyExists"
    PASSWORD_WEAK = "error.validation.passwordWeak"
    LAST_ACTIVE_ADMIN_PROTECTED = "error.validation.lastActiveAdminProtected"
    TEXT_CONTENT_TOO_LARGE = "error.validation.textContentTooLarge"
    MODEL_ANNOTATION_SOURCE_NOT_FOUND = "error.validation.modelAnnotationSourceNotFound"
    MODEL_ANNOTATION_DESTINATION_NOT_FOUND = "error.validation.modelAnnotationDestinationNotFound"
    MODEL_ANNOTATION_CONFLICT = "error.validation.modelAnnotationConflict"


class ServerErrorCode(CategorizedErrorCode):
    """Server error codes."""

    INTERNAL_ERROR = "error.server.internalError"
    CONFIGURATION_ERROR = "error.server.configurationError"
    NOT_FOUND = "error.server.notFound"
    METHOD_NOT_ALLOWED = "error.server.methodNotAllowed"
    MODEL_LEASE_CONTROL_REVISION_CONFLICT = "error.server.modelLeaseControlRevisionConflict"
    WORKFLOW_REVISION_CONFLICT = "error.server.workflowRevisionConflict"
    WORKFLOW_PRESET_UPDATE_CONFLICT = "error.server.workflowPresetUpdateConflict"
    RUNTIME_CONTRACT_VERSION_MISMATCH = "error.server.runtimeContractVersionMismatch"


class SetupErrorCode(CategorizedErrorCode):
    """Setup security boundary error codes."""

    CLAIM_REJECTED = "error.setup.claimRejected"
    INSTALLATION_ALREADY_COMPLETE = "error.setup.installationAlreadyComplete"
    REQUEST_ORIGIN_REJECTED = "error.setup.requestOriginRejected"


class MediaErrorCode(CategorizedErrorCode):
    """Media upload / storage error codes."""

    UNSUPPORTED_MIME_TYPE = "error.media.unsupportedMimeType"
    FILE_TOO_LARGE = "error.media.fileTooLarge"
    TOO_MANY_FILES = "error.media.tooManyFiles"
    UPLOAD_NOT_FOUND = "error.media.uploadNotFound"
    STORAGE_ERROR = "error.media.storageError"
    INVALID_PURPOSE = "error.media.invalidPurpose"
    PAYLOAD_TOO_LARGE = "error.media.payloadTooLarge"
    MEDIA_IN_USE = "error.media.mediaInUse"
    MEDIA_TRANSFORM_BUSY = "error.media.transformBusy"
    MEDIA_INTEGRITY_ERROR = "error.media.integrityError"


type ErrorCode = (
    AuthErrorCode
    | ChatErrorCode
    | DatabaseErrorCode
    | ExternalApiErrorCode
    | ProviderErrorCode
    | ValidationErrorCode
    | ServerErrorCode
    | MediaErrorCode
    | SetupErrorCode
)

ERROR_CODE_CATEGORY: Mapping[type[CategorizedErrorCode], ErrorCategory] = {
    AuthErrorCode: ErrorCategory.AUTH,
    ChatErrorCode: ErrorCategory.CHAT,
    DatabaseErrorCode: ErrorCategory.DATABASE,
    ExternalApiErrorCode: ErrorCategory.EXTERNAL,
    ProviderErrorCode: ErrorCategory.PROVIDER,
    ValidationErrorCode: ErrorCategory.VALIDATION,
    ServerErrorCode: ErrorCategory.SERVER,
    MediaErrorCode: ErrorCategory.MEDIA,
    SetupErrorCode: ErrorCategory.SETUP,
}


def is_error_code(raw: object) -> bool:
    """Return whether a raw value belongs to the current closed error-code vocabulary."""
    return isinstance(raw, str) and any(raw in enum_type for enum_type in ERROR_CODE_CATEGORY)


LLM_ERROR_CATEGORY_FALLBACK_CODE: Mapping[ErrorCategory, ErrorCode] = {
    ErrorCategory.EXTERNAL: ExternalApiErrorCode.OPENAI_ERROR,
    ErrorCategory.PROVIDER: ProviderErrorCode.PROVIDER_NOT_FOUND,
}


def build_app_exception(
    error_code: ErrorCode,
    message: str | None = None,
    *,
    context: Mapping[str, JsonValue] | None = None,
    workflow_error_policy: WorkflowErrorPolicyInfo | None = None,
):
    """Factory to create AppException with optional contextual metadata."""
    from filomesa.domain.errors.exceptions import AppException

    return AppException(
        error_code,
        message=message,
        context=context,
        workflow_error_policy=workflow_error_policy,
    )


__all__ = [
    "AuthErrorCode",
    "ChatErrorCode",
    "CategorizedErrorCode",
    "DatabaseErrorCode",
    "ErrorCategory",
    "ErrorCode",
    "ERROR_CODE_CATEGORY",
    "ExternalApiErrorCode",
    "LLM_ERROR_CATEGORY_FALLBACK_CODE",
    "MediaErrorCode",
    "ProviderErrorCode",
    "ServerErrorCode",
    "SetupErrorCode",
    "ValidationErrorCode",
    "WorkflowFallbackControl",
    "WorkflowErrorPolicyInfo",
    "WorkflowControl",
    "WorkflowPolicySource",
    "build_app_exception",
    "is_error_code",
]

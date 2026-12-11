"""Error response data structure for domain layer."""

from __future__ import annotations

from typing import cast

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.errors.codes import ErrorCategory, ErrorCode, WorkflowErrorPolicyInfo
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeContractVersion
from filomesa.domain.value_objects.identifiers import ActionId, ErrorId, RequestCorrelationId, SessionId
from filomesa.domain.value_objects.json_types import JsonObject, JsonValue


class ErrorDebugDetails(BaseModel):
    """Allowlisted development-only diagnostics for one error occurrence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    exception_type: str | None = None
    message: str | None = None
    stack: str | None = None
    source_location: str | None = None
    operation: str | None = None
    resource_identity: str | None = None
    provider_status: int | None = None
    provider_code: str | int | None = None
    validation_path: list[str] | None = None
    stream_phase: str | None = None


class ErrorResponseData(BaseModel):
    """Domain model for error response data.

    This is a pure data structure that represents the shape of error responses.
    Infrastructure and Presentation layers can convert this to their specific formats.
    """

    model_config = ConfigDict(frozen=True)

    detail: str | None = Field(description="Error message")
    error_id: ErrorId = Field(description="Unique error occurrence identifier")
    request_correlation_id: RequestCorrelationId | None = Field(
        default=None,
        description="Request correlation identifier when one exists",
    )
    action_id: ActionId | None = Field(default=None, description="Action identifier when one exists")
    session_id: SessionId | None = Field(default=None, description="Chat session identifier when one exists")
    error_code: ErrorCode = Field(description="Specific error code")
    category: ErrorCategory = Field(description="Error category")
    context: dict[str, JsonValue] | None = Field(default=None, description="Error context")
    workflow_error_policy: WorkflowErrorPolicyInfo | None = Field(
        description="Workflow error policy resolution metadata",
    )
    timestamp: str | None = Field(default=None, description="Error timestamp")
    expected_version: RuntimeContractVersion | None = Field(
        default=None,
        description="Expected runtime contract version for an upgrade-required response",
    )
    upgrade_required: bool = Field(default=False, description="Whether the caller must upgrade before retrying")
    debug: ErrorDebugDetails | None = Field(default=None, description="Development-only structured diagnostics")

    @classmethod
    def from_exception(
        cls,
        exception: object,
        timestamp: str | None = None,
        *,
        occurrence_context: ErrorOccurrenceContext | None = None,
        debug: ErrorDebugDetails | None = None,
    ) -> ErrorResponseData:
        """Create ErrorResponseData from AppException.

        Args:
            exception: AppException instance
            timestamp: Optional timestamp in ISO format. If not provided, current UTC time is used.

        Returns:
            ErrorResponseData instance
        """
        from filomesa.domain.errors.exceptions import AppException

        if not isinstance(exception, AppException):
            msg = f"Expected AppException, got {type(exception)}"
            raise TypeError(msg)

        runtime_mismatch = exception.error_code.value == "error.server.runtimeContractVersionMismatch"
        occurrence = occurrence_context or ErrorOccurrenceContext.create(timestamp=timestamp)
        return cls(
            detail=exception.message,
            error_id=occurrence.error_id,
            error_code=exception.error_code,
            category=exception.category,
            context=exception.context if exception.context else None,
            workflow_error_policy=exception.workflow_error_policy,
            request_correlation_id=occurrence.request_correlation_id,
            action_id=occurrence.action_id,
            session_id=occurrence.session_id,
            timestamp=occurrence.timestamp,
            expected_version=(RuntimeContractVersion.V1 if runtime_mismatch else None),
            upgrade_required=runtime_mismatch,
            debug=debug,
        )

    def to_dict(self) -> JsonObject:
        """Convert to dictionary format for serialization."""
        workflow_error_policy = (
            cast(JsonObject, self.workflow_error_policy.model_dump(mode="json"))
            if self.workflow_error_policy is not None
            else None
        )
        return {
            "detail": self.detail,
            "error_id": str(self.error_id),
            "error_code": self.error_code.value,
            "category": self.category.value,
            "context": self.context,
            "workflow_error_policy": workflow_error_policy,
            "timestamp": self.timestamp,
            "expected_version": int(self.expected_version) if self.expected_version is not None else None,
            "upgrade_required": self.upgrade_required,
            **({"request_correlation_id": str(self.request_correlation_id)} if self.request_correlation_id else {}),
            **({"action_id": str(self.action_id)} if self.action_id else {}),
            **({"session_id": str(self.session_id)} if self.session_id else {}),
            **({"debug": self.debug.model_dump(mode="json")} if self.debug is not None else {}),
        }

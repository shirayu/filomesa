"""Custom exception classes with type safety and structured metadata."""

from __future__ import annotations

from collections.abc import Mapping
from typing import cast

from filomesa.domain.errors.codes import ErrorCategory, ErrorCode, WorkflowErrorPolicyInfo
from filomesa.domain.errors.occurrence import ErrorOccurrenceContext
from filomesa.domain.value_objects.json_types import JsonObject, JsonValue


class AppException(Exception):  # noqa: N818
    """Simplified application exception class following Clean Architecture principles.

    Stores the originating error code together with optional, structured metadata
    that downstream layers can use for logging or tracing.
    """

    def __init__(
        self,
        error_code: ErrorCode,
        message: str | None = None,
        *,
        context: Mapping[str, JsonValue] | None = None,
        headers: Mapping[str, str] | None = None,
        workflow_error_policy: WorkflowErrorPolicyInfo | Mapping[str, object] | None = None,
    ):
        self.error_code = error_code
        self.message = message
        self.context: JsonObject = dict(context) if context else {}
        self.headers = dict(headers) if headers else None
        self.workflow_error_policy = (
            None
            if workflow_error_policy is None
            else (
                workflow_error_policy
                if isinstance(workflow_error_policy, WorkflowErrorPolicyInfo)
                else WorkflowErrorPolicyInfo.model_validate(workflow_error_policy)
            )
        )
        super().__init__(message or error_code.value)

    @property
    def category(self) -> ErrorCategory:
        """Get error category from error code."""
        return self.error_code.category

    def to_log_payload(self, occurrence_context: ErrorOccurrenceContext | None = None) -> JsonObject:
        """Return structured data suitable for logging."""
        payload: JsonObject = {
            "error_code": self.error_code.value,
            "category": self.category.value,
        }
        if occurrence_context is not None:
            payload.update(occurrence_context.to_log_fields())
        if self.message is not None:
            payload["message"] = self.message
        if self.context:
            payload["context"] = self.context
        if self.workflow_error_policy is not None:
            payload["workflow_error_policy"] = cast(
                JsonObject,
                self.workflow_error_policy.model_dump(mode="json"),
            )
        return payload

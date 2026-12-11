"""Request-scoped identity shared by public error responses and logs."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import ActionId, ErrorId, RequestCorrelationId, SessionId


class ErrorOccurrenceContext(BaseModel):
    """Immutable identity of one externally observable error occurrence."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    error_id: ErrorId = Field(description="Unique identifier for this error occurrence")
    request_correlation_id: RequestCorrelationId | None = Field(
        default=None,
        description="Request correlation identifier when one exists",
    )
    action_id: ActionId | None = Field(default=None, description="Action identifier when one exists")
    session_id: SessionId | None = Field(default=None, description="Chat session identifier when one exists")
    timestamp: str = Field(description="UTC time at which the occurrence was created")

    @classmethod
    def create(
        cls,
        *,
        request_correlation_id: RequestCorrelationId | None = None,
        action_id: ActionId | None = None,
        session_id: SessionId | None = None,
        timestamp: str | None = None,
    ) -> ErrorOccurrenceContext:
        """Create one occurrence context at the first public error boundary."""
        return cls(
            error_id=uuid4(),
            request_correlation_id=request_correlation_id,
            action_id=action_id,
            session_id=session_id,
            timestamp=timestamp or datetime.now(UTC).isoformat(),
        )

    def to_log_fields(self) -> dict[str, str]:
        """Return the occurrence fields shared by response-correlated logs."""
        fields = {
            "error_id": str(self.error_id),
            "timestamp": self.timestamp,
        }
        if self.request_correlation_id is not None:
            fields["request_correlation_id"] = str(self.request_correlation_id)
        if self.action_id is not None:
            fields["action_id"] = str(self.action_id)
        if self.session_id is not None:
            fields["session_id"] = str(self.session_id)
        return fields


__all__ = ["ErrorOccurrenceContext"]

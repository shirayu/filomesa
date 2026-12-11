from collections.abc import Iterator
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ErrorCode
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.presentation.cli.auth_state import CLIAuthKind
from filomesa.presentation.schemas.error import ErrorResponse

ResponseModelT = TypeVar("ResponseModelT", bound=BaseModel)


class APIClientConfig(BaseModel):
    """HTTP configuration for the CLI API client."""

    model_config = ConfigDict(frozen=True)

    server_url: str
    credential_type: CLIAuthKind | None = None
    api_key: str | None = None
    timeout_seconds: DurationSeconds = (  # lint: policy-default-exempt - CLI transport timeout
        30
    )


class ErrorEnvelope(BaseModel):
    """HTTPException-compatible error envelope returned by FastAPI."""

    detail: ErrorResponse | str | None = None
    error_code: ErrorCode | None = None
    category: str | None = None
    context: dict[str, Any] | None = None
    timestamp: str | None = None


class CLIAPIClientInterface(Protocol):
    """Interface for CLI server interactions."""

    def request_json(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        form_body: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> dict[str, Any]:
        """Execute an HTTP request and decode a JSON object response."""
        ...  # pragma: no cover

    def request_model(
        self,
        method: str,
        path: str,
        *,
        response_model: type[ResponseModelT],
        json_body: dict[str, Any] | None = None,
        form_body: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> ResponseModelT:
        """Execute an HTTP request and decode a Pydantic response model."""
        ...  # pragma: no cover

    def request_sse(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        form_body: dict[str, str] | None = None,
        authenticated: bool = True,
    ) -> Iterator[str]:
        """Execute an HTTP request and yield SSE data payloads."""
        ...  # pragma: no cover

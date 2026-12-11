"""Provider-neutral llama-swap configuration readback contracts."""

from enum import StrEnum

from pydantic import BaseModel, Field


class LlamaSwapReadbackStatus(StrEnum):
    """Whether the upstream configuration snapshot was read successfully."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class LlamaSwapReadbackUnavailableReason(StrEnum):
    """Stable reasons for an unavailable upstream configuration snapshot."""

    UNSUPPORTED_VERSION = "unsupported_version"
    MCP_NOT_FOUND = "mcp_not_found"
    AUTH_UNAUTHORIZED = "auth_unauthorized"
    AUTH_FORBIDDEN = "auth_forbidden"
    TIMEOUT = "timeout"
    MALFORMED_RESULT = "malformed_result"
    SCHEMA_UNKNOWN = "schema_unknown"
    UPSTREAM_UNAVAILABLE = "upstream_unavailable"


class LlamaSwapConfigValueState(StrEnum):
    """How an upstream value was resolved."""

    EXPLICIT = "explicit"
    UPSTREAM_DEFAULT = "upstream_default"
    INHERITED = "inherited"
    UNAVAILABLE = "unavailable"


class LlamaSwapHealthCheckTimeout(BaseModel):
    """The llama-swap model health-check timeout and its resolution source."""

    state: LlamaSwapConfigValueState
    seconds: int | None = Field(default=None, ge=1)


class LlamaSwapSendLoadingState(BaseModel):
    """A global or model-level send-loading-state value."""

    state: LlamaSwapConfigValueState
    value: bool | None = None
    source: str | None = None


class LlamaSwapConfigReadback(BaseModel):
    """Narrow, secret-free snapshot exposed by the provider admin API."""

    status: LlamaSwapReadbackStatus
    reason: LlamaSwapReadbackUnavailableReason | None = None
    version: str | None = None
    health_check_timeout: LlamaSwapHealthCheckTimeout
    global_send_loading_state: LlamaSwapSendLoadingState
    models: dict[str, LlamaSwapSendLoadingState] | None = None


__all__ = [
    "LlamaSwapConfigReadback",
    "LlamaSwapConfigValueState",
    "LlamaSwapHealthCheckTimeout",
    "LlamaSwapReadbackStatus",
    "LlamaSwapReadbackUnavailableReason",
    "LlamaSwapSendLoadingState",
]

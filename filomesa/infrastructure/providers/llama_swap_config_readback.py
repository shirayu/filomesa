from __future__ import annotations

import asyncio
from enum import StrEnum

import httpx2
from pydantic import BaseModel, Field, ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.llama_swap_config import (
    LlamaSwapConfigReadback,
    LlamaSwapReadbackUnavailableReason,
)
from filomesa.domain.value_objects.llama_swap_version import LlamaSwapEligibility
from filomesa.infrastructure.config.provider_defaults import LLAMA_SWAP_CONFIG_READBACK_TIMEOUT_SECONDS
from filomesa.infrastructure.providers.llama_swap_config_parser import (
    build_readback,
    parse_yaml_text,
    unavailable,
)
from filomesa.infrastructure.providers.llama_swap_version import classify_version_payload

_MCP_PROTOCOL_VERSION = "2026-07-28"
_MCP_TOOL_NAME = "config__get_config"
_CONFIG_QUERY = (
    "{healthCheckTimeout: .healthCheckTimeout, sendLoadingState: .sendLoadingState, "
    "models: (.models | to_entries | map({id: .key, sendLoadingState: .value.sendLoadingState}))}"
)


class _McpJsonRpcVersion(StrEnum):
    V2 = "2.0"


class _McpMethod(StrEnum):
    TOOLS_CALL = "tools/call"


class _McpToolName(StrEnum):
    CONFIG_GET = "config__get_config"


class _UpstreamResponseError(Exception):
    """Internal control-flow error for a normalized readback failure."""

    def __init__(
        self,
        reason: LlamaSwapReadbackUnavailableReason,
        *,
        version: str | None = None,
    ) -> None:
        self.reason = reason
        self.version = version


class _McpError(BaseModel):
    code: int | None = None
    message: str | None = None


class _McpTextContent(BaseModel):
    type: str
    text: str | None = None


class _McpResult(BaseModel):
    content: list[_McpTextContent] = Field(
        default_factory=lambda: list[_McpTextContent](),
    )


class _McpResponse(BaseModel):
    result: _McpResult | None = None
    error: _McpError | None = None


class _ToolArguments(BaseModel):
    query: str


class _ToolsCallParams(BaseModel):
    name: _McpToolName = _McpToolName.CONFIG_GET
    arguments: _ToolArguments


class _ToolsCallRequest(BaseModel):
    jsonrpc: _McpJsonRpcVersion = _McpJsonRpcVersion.V2
    # lint: primitive-type-exempt - JSON-RPC request identifier is an upstream protocol integer
    id: int = 2
    method: _McpMethod = _McpMethod.TOOLS_CALL
    params: _ToolsCallParams


class LlamaSwapConfigReadbackClient:
    """Read and normalize the supported llama-swap configuration contract."""

    def __init__(
        self,
        model_management_url: str | None,
        httpx_client: httpx2.AsyncClient | None,
        *,
        api_key: str | None = None,
        enabled: bool = False,
    ) -> None:
        self._url = model_management_url.rstrip("/") if model_management_url else None
        self._client = httpx_client
        self._api_key = api_key
        self._enabled = enabled

    @property
    def supported(self) -> bool:
        """Return whether the adapter is enabled and has an upstream client."""
        return self._enabled and self._url is not None and self._client is not None

    async def read(self) -> LlamaSwapConfigReadback:
        """Return the narrow cold-start snapshot or a typed unavailable result."""
        if not self.supported:
            return unavailable(LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION)
        version: str | None = None
        try:
            compatibility = classify_version_payload(self._json_response(await self._get("/api/version")))
            version = compatibility.actual_version
            if compatibility.eligibility is LlamaSwapEligibility.UNSUPPORTED:
                return unavailable(LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION, version=version)
            if compatibility.eligibility is not LlamaSwapEligibility.SUPPORTED:
                return unavailable(LlamaSwapReadbackUnavailableReason.SCHEMA_UNKNOWN, version=version)
            payload = parse_yaml_text(await self._call_config_tool(_CONFIG_QUERY))
            return build_readback(version, payload)
        except asyncio.CancelledError:
            raise
        except _UpstreamResponseError as error:
            return unavailable(error.reason, version=error.version or version)
        except httpx2.TimeoutException:
            return unavailable(LlamaSwapReadbackUnavailableReason.TIMEOUT, version=version)
        except AppException, ValidationError, TypeError:
            return unavailable(LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT, version=version)
        except httpx2.HTTPError:
            return unavailable(LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE, version=version)
        except Exception:
            return unavailable(LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE, version=version)

    async def _call_config_tool(self, query: str) -> str:
        request = _ToolsCallRequest(params=_ToolsCallParams(arguments=_ToolArguments(query=query)))
        payload = await self._post_mcp(request, method=_McpMethod.TOOLS_CALL, tool_name=_MCP_TOOL_NAME)
        if payload.result is None:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT)
        texts = [item.text for item in payload.result.content if item.type == "text" and item.text is not None]
        if len(texts) != 1:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT)
        return texts[0]

    async def _get(self, suffix: str) -> httpx2.Response:
        assert self._url is not None
        assert self._client is not None
        url = f"{self._url}{suffix}"
        if self._api_key is None:
            return await self._client.get(url, timeout=LLAMA_SWAP_CONFIG_READBACK_TIMEOUT_SECONDS)
        return await self._client.get(
            url, timeout=LLAMA_SWAP_CONFIG_READBACK_TIMEOUT_SECONDS, headers=self._auth_headers()
        )

    async def _post_mcp(
        self,
        request: BaseModel,
        *,
        method: _McpMethod,
        tool_name: str,
    ) -> _McpResponse:
        assert self._url is not None
        assert self._client is not None
        headers = {
            "Content-Type": "application/json",
            "Mcp-Protocol-Version": _MCP_PROTOCOL_VERSION,
            "Mcp-Method": method,
            "Mcp-Name": tool_name,
        }
        headers.update(self._auth_headers())
        response = await self._client.post(
            f"{self._url}/api/mcp",
            json=request.model_dump(mode="json", exclude_none=True),
            timeout=LLAMA_SWAP_CONFIG_READBACK_TIMEOUT_SECONDS,
            headers=headers,
        )
        payload = self._json_response(response)
        try:
            parsed = _McpResponse.model_validate(payload)
        except ValidationError as error:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT) from error
        if parsed.error is not None:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE)
        return parsed

    @staticmethod
    def _json_response(response: httpx2.Response) -> object:
        status_code = response.status_code
        if status_code == 401:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.AUTH_UNAUTHORIZED)
        if status_code == 403:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.AUTH_FORBIDDEN)
        if status_code == 404:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.MCP_NOT_FOUND)
        if status_code >= 400:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.UPSTREAM_UNAVAILABLE)
        try:
            response.raise_for_status()
            return response.json()
        except httpx2.TimeoutException:
            raise
        except (httpx2.HTTPError, ValueError, TypeError) as error:
            raise _UpstreamResponseError(LlamaSwapReadbackUnavailableReason.MALFORMED_RESULT) from error

    def _auth_headers(self) -> dict[str, str]:
        return {} if self._api_key is None else {"Authorization": f"Bearer {self._api_key}"}


__all__ = ["LlamaSwapConfigReadbackClient"]

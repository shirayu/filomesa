"""llama-swap ``/api/version`` acquisition and failure classification."""

from __future__ import annotations

import asyncio

import httpx2
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.value_objects.llama_swap_version import (
    LlamaSwapCompatibility,
    LlamaSwapEligibilityReason,
    evaluate_llama_swap_version,
    unknown_llama_swap_compatibility,
)
from filomesa.infrastructure.config.provider_defaults import LLAMA_SWAP_VERSION_TIMEOUT_SECONDS


def classify_version_payload(payload: object) -> LlamaSwapCompatibility:
    """Classify a decoded ``/api/version`` body without trusting its shape."""
    try:
        fields = TypeAdapter(dict[str, object]).validate_python(payload)
    except ValidationError:
        return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_MALFORMED_RESPONSE)
    version = fields.get("version")
    if version is None:
        return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_MISSING)
    if not isinstance(version, str):
        return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_MALFORMED_RESPONSE)
    if not version.strip():
        return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_MISSING)
    return evaluate_llama_swap_version(version)


class LlamaSwapVersionProbe:
    """Fetch the upstream version and report expected failures as unknown compatibility."""

    def __init__(
        self,
        model_management_url: str | None,
        httpx_client: httpx2.AsyncClient | None,
        *,
        api_key: str | None = None,
    ) -> None:
        self._url = model_management_url.rstrip("/") if model_management_url else None
        self._client = httpx_client
        self._api_key = api_key

    @property
    def supported(self) -> bool:
        """Return whether an upstream URL and HTTP client are available."""
        return self._url is not None and self._client is not None

    async def probe(self) -> LlamaSwapCompatibility:
        """Return the compatibility result; only cancellation propagates."""
        if self._url is None or self._client is None:
            return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_UPSTREAM_UNAVAILABLE)
        headers = {} if self._api_key is None else {"Authorization": f"Bearer {self._api_key}"}
        try:
            response = await self._client.get(
                f"{self._url}/api/version", timeout=LLAMA_SWAP_VERSION_TIMEOUT_SECONDS, headers=headers
            )
            if response.status_code >= 400:
                return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_UPSTREAM_UNAVAILABLE)
            return classify_version_payload(response.json())
        except asyncio.CancelledError:
            raise
        except httpx2.TimeoutException:
            return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_TIMEOUT)
        except ValueError, TypeError:
            return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_MALFORMED_RESPONSE)
        except Exception:
            return unknown_llama_swap_compatibility(LlamaSwapEligibilityReason.VERSION_UPSTREAM_UNAVAILABLE)


__all__ = ["LlamaSwapVersionProbe", "classify_version_payload"]

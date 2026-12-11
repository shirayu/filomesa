from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from typing import Any

import httpx2
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from filomesa.domain.errors.codes import ExternalApiErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.llama_swap_config import LlamaSwapConfigReadback
from filomesa.domain.value_objects.llama_swap_version import LlamaSwapCompatibility
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_performance import ProviderPerformanceStats
from filomesa.infrastructure.config.provider_defaults import (
    MODEL_MANAGER_MODEL_STATE_TIMEOUT_SECONDS,
    MODEL_MANAGER_SSE_LINE_TIMEOUT_SECONDS,
)
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.providers.inference_pause import InferencePauseTracker, StatusFeed
from filomesa.infrastructure.providers.llama_swap_config_readback import LlamaSwapConfigReadbackClient
from filomesa.infrastructure.providers.llama_swap_version import LlamaSwapVersionProbe
from filomesa.infrastructure.providers.model_status_events import (
    iter_lines_with_timeout,
)
from filomesa.infrastructure.providers.performance_stats import parse_performance_response

logger = get_logger(__name__)


class _RunningModelEntry(BaseModel):
    provider_model_id: ProviderModelId = Field(validation_alias="model")
    state: str


class _RunningModelsResponse(BaseModel):
    running: list[_RunningModelEntry]


class ModelManager:
    """Client for model loading, unloading, status, and telemetry."""

    def __init__(
        self,
        model_management_url: str | None = None,
        httpx_client: httpx2.AsyncClient | None = None,
        *,
        supports_performance_stats: bool = False,
        supports_llama_swap_config_readback: bool = False,
        api_key: str | None = None,
    ) -> None:
        self._model_management_url = model_management_url.rstrip("/") if model_management_url else None
        self._httpx_client = httpx_client
        self._supports_performance_stats = supports_performance_stats
        self._supports_llama_swap_config_readback = supports_llama_swap_config_readback
        self._api_key = api_key
        self._pause = InferencePauseTracker()
        self._version_probe = LlamaSwapVersionProbe(model_management_url, httpx_client, api_key=api_key)
        self._readback_client = LlamaSwapConfigReadbackClient(
            model_management_url,
            httpx_client,
            api_key=api_key,
            enabled=supports_llama_swap_config_readback,
        )

    @property
    def supports_model_management(self) -> bool:
        """Return whether management operations are configured."""
        return self._model_management_url is not None and self._httpx_client is not None

    @property
    def supports_performance_stats(self) -> bool:
        """Return whether performance stats are configured."""
        return (
            self._supports_performance_stats
            and self._model_management_url is not None
            and self._httpx_client is not None
        )

    @property
    def is_llama_swap(self) -> bool:
        """Return whether the owning provider was declared as a llama-swap upstream."""
        return self._supports_llama_swap_config_readback

    @property
    def supports_llama_swap_config_readback(self) -> bool:
        """Return whether llama-swap config readback is configured."""
        return self._supports_llama_swap_config_readback and self._readback_client.supported

    def _auth_headers(self) -> dict[str, str]:
        if self._api_key is None:
            return {}
        return {"Authorization": f"Bearer {self._api_key}"}

    def _request_kwargs(self, **kwargs: object) -> dict[str, Any]:
        headers = self._auth_headers()
        if headers:
            existing_headers = kwargs.get("headers")
            merged_headers: dict[str, str] = {}
            if isinstance(existing_headers, dict):
                merged_headers.update(TypeAdapter(dict[str, str]).validate_python(existing_headers))
            merged_headers.update(headers)
            kwargs["headers"] = merged_headers
        return kwargs

    async def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        """Stream ready and starting model snapshots from the upstream SSE endpoint.

        Yields the current ready model IDs and starting entries each time a valid update arrives. The
        first valid snapshot of every connection, and any later change of the
        observable catalog identity, carries a refresh obligation. Transport
        failure yields an empty ready snapshot without one that retains the loading state.
        Returns immediately (no yields) when model management is not configured.
        Reconnects after errors with a 3-second backoff; CancelledError propagates.
        """
        if not self._model_management_url or not self._httpx_client:
            logger.debug("Model management not configured, stream_model_status is a no-op")
            return

        url = f"{self._model_management_url}/api/events"

        while True:
            feed = StatusFeed(self._pause)
            try:
                async with self._httpx_client.stream("GET", url, **self._request_kwargs(timeout=None)) as response:
                    response.raise_for_status()
                    self._pause.connection_established()
                    lines = iter_lines_with_timeout(response, MODEL_MANAGER_SSE_LINE_TIMEOUT_SECONDS)
                    async for line in lines:  # lint: allow-raw-async-for - the line iterator has a per-read timeout
                        snapshot = feed.accept(line)
                        if snapshot is not None:
                            yield snapshot
                # Clean EOF: the confirmed value no longer describes a live connection.
                paused_models = self._pause.paused_model_ids()
                self._pause.connection_lost()
                if paused_models:
                    yield ModelStatusSnapshot()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.warning(
                    "stream_model_status failed, reconnecting in %ss",
                    f"{MODEL_MANAGER_MODEL_STATE_TIMEOUT_SECONDS:g}",
                )
                self._pause.connection_lost()
                yield ModelStatusSnapshot()
                await asyncio.sleep(MODEL_MANAGER_MODEL_STATE_TIMEOUT_SECONDS)

    def is_model_paused(self, provider_model_id: ProviderModelId) -> bool:
        """Return whether the upstream is confirmed paused for this provider-local model."""
        return self._pause.is_model_paused(provider_model_id)

    async def load_model(self, provider_model_id: ProviderModelId) -> None:
        """Load a provider-local model for inference.

        Raises:
            AppException: If the model fails to load
        """
        if not self._model_management_url or not self._httpx_client:
            logger.debug(f"Model management not configured, skipping load for {provider_model_id}")
            return

        try:
            logger.debug(f"Loading model: {provider_model_id}")
            response = await self._httpx_client.get(
                f"{self._model_management_url}/upstream/{provider_model_id}/", **self._request_kwargs()
            )
            response.raise_for_status()
        except httpx2.TimeoutException:
            logger.error("Timeout while loading model %s", provider_model_id)
            raise AppException(
                ExternalApiErrorCode.MODEL_LOAD_ERROR, f"Timeout loading model: {provider_model_id}"
            ) from None
        except httpx2.HTTPError:
            logger.error("HTTP error while loading model %s", provider_model_id)
            raise AppException(
                ExternalApiErrorCode.MODEL_LOAD_ERROR, f"Failed to load model: {provider_model_id}"
            ) from None
        except Exception:
            logger.error("Unexpected error loading model %s", provider_model_id)
            raise AppException(
                ExternalApiErrorCode.MODEL_LOAD_ERROR, f"Unexpected error loading model: {provider_model_id}"
            ) from None

    async def get_model_state(self, provider_model_id: ProviderModelId) -> str | None:
        """Return the current upstream state for a model when available.

        This is best-effort readiness information; unavailable management endpoints
        must not stop a chat request.
        """
        model_management_url = self._model_management_url
        httpx_client = self._httpx_client
        if not model_management_url or httpx_client is None:
            logger.debug("Model management not configured, skipping get_model_state")
            return None

        try:
            response = await httpx_client.get(
                f"{model_management_url}/running",
                **self._request_kwargs(timeout=MODEL_MANAGER_MODEL_STATE_TIMEOUT_SECONDS),
            )
            response.raise_for_status()
            running_models = _RunningModelsResponse.model_validate(response.json())
            for entry in running_models.running:
                if entry.provider_model_id == provider_model_id:
                    return entry.state
            return None
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("Failed to fetch model state for %s", provider_model_id)
            return None

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        """Unload a provider-local model from inference.

        Raises:
            AppException: If the model fails to unload
        """
        if not self._model_management_url or not self._httpx_client:
            logger.debug(f"Model management not configured, skipping unload for {provider_model_id}")
            return

        try:
            logger.debug(f"Unloading model: {provider_model_id}")
            response = await self._httpx_client.post(
                f"{self._model_management_url}/api/models/unload/{provider_model_id}",
                **self._request_kwargs(),
            )
            response.raise_for_status()
        except httpx2.TimeoutException:
            logger.error("Timeout while unloading model %s", provider_model_id)
            raise AppException(
                ExternalApiErrorCode.MODEL_UNLOAD_ERROR, f"Timeout unloading model: {provider_model_id}"
            ) from None
        except httpx2.HTTPError:
            logger.error("HTTP error while unloading model %s", provider_model_id)
            raise AppException(
                ExternalApiErrorCode.MODEL_UNLOAD_ERROR, f"Failed to unload model: {provider_model_id}"
            ) from None
        except Exception:
            logger.error("Unexpected error unloading model %s", provider_model_id)
            raise AppException(
                ExternalApiErrorCode.MODEL_UNLOAD_ERROR,
                f"Unexpected error unloading model: {provider_model_id}",
            ) from None

    async def get_performance_stats(self) -> ProviderPerformanceStats | None:
        """Fetch current GPU performance stats, or None if unavailable.

        Failures are normalized to None so telemetry never fails provider CRUD
        or chat flows. Ring-buffer histories are collapsed to one entry per GPU.
        """
        if not self._supports_performance_stats or not self._model_management_url or not self._httpx_client:
            logger.debug("Performance stats not configured, get_performance_stats is a no-op")
            return None

        try:
            response = await self._httpx_client.get(
                f"{self._model_management_url}/api/performance", **self._request_kwargs()
            )
            # llama-swap returns 503 + {"enabled": false} when perf collection is off upstream;
            # that is a normal disabled state, not a transport failure, so check enabled first.
            stats = parse_performance_response(response)
            if stats is None:
                logger.debug("Performance stats disabled upstream")
                return None

            response.raise_for_status()
            return stats
        except asyncio.CancelledError:
            raise
        except httpx2.TimeoutException:
            logger.warning("Timeout while fetching performance stats")
            return None
        except httpx2.HTTPError as error:
            logger.warning("Failed to fetch performance stats: %s", type(error).__name__)
            return None
        except (ValidationError, ValueError, TypeError) as error:
            # An unparseable payload usually means an upstream format change (llama-swap v278 replaced
            # gpu_stats/sys_stats with devices/series); keep the reason visible instead of reporting no GPUs.
            logger.warning("Unparseable performance stats payload: %s: %.500s", type(error).__name__, error)
            return None

    async def get_llama_swap_config(self) -> LlamaSwapConfigReadback:
        return await self._readback_client.read()

    async def get_llama_swap_compatibility(self) -> LlamaSwapCompatibility:
        return await self._version_probe.probe()

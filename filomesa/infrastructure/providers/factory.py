"""LLM Provider factory for creating provider instances based on configuration."""

from urllib.parse import urlsplit, urlunsplit

import httpx2
from openai import AsyncOpenAI

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from filomesa.infrastructure.providers.url_logging import safe_url_for_logging

logger = get_logger(__name__)
PROVIDER_CLIENT_MAX_RETRIES = 2


def _resolve_model_management_url(
    provider_type: ProviderType,
    base_url: str,
    model_management_url: str | None,
) -> str | None:
    if model_management_url:
        return model_management_url
    if provider_type is ProviderType.LLAMA_SWAP:
        parsed = urlsplit(base_url)
        return urlunsplit((parsed.scheme, parsed.netloc, "", "", "")).rstrip("/")
    return None


def _resolve_llama_cpp_props_url(provider_type: ProviderType, base_url: str) -> str | None:
    if provider_type is not ProviderType.LLAMA_CPP:
        return None
    parsed = urlsplit(base_url)
    path = parsed.path.rstrip("/")
    if path.endswith("/v1"):
        path = path[:-3]
    return urlunsplit((parsed.scheme, parsed.netloc, f"{path}/props", "", ""))


def create_llm_provider_from_config(
    config: ProviderConfig,
    *,
    api_key: str | None,
    httpx_client: httpx2.AsyncClient,
    openai_http_client: httpx2.AsyncClient | None = None,
    storage: MediaStorageInterface | None = None,
    supports_litellm_catalog: bool | None = None,
) -> LLMProviderInterface:
    """Create LLM provider instance from provider configuration."""
    try:
        provider_type = ProviderType(config.provider_type.lower())
    except ValueError as exc:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            f"Unsupported provider type: {config.provider_type}",
        ) from exc

    logger.info(
        "Creating OpenAI-compatible provider: id=%s base_url=%s", config.id, safe_url_for_logging(config.base_url)
    )
    openai_client = AsyncOpenAI(
        base_url=config.base_url,
        api_key=api_key or "dummy-key",
        timeout=config.timeout_seconds,
        http_client=openai_http_client,
        max_retries=PROVIDER_CLIENT_MAX_RETRIES,
    )
    resolved_model_management_url = _resolve_model_management_url(
        provider_type,
        config.base_url,
        config.model_management_url,
    )
    llama_cpp_props_url = _resolve_llama_cpp_props_url(provider_type, config.base_url)
    return OpenAICompatibleProvider(
        openai_client=openai_client,
        api_key=api_key,
        model_management_url=resolved_model_management_url,
        llama_cpp_props_url=llama_cpp_props_url,
        httpx_client=httpx_client,
        stream_first_token_timeout_seconds=config.stream_first_token_timeout_seconds,
        stream_inter_chunk_timeout_seconds=config.stream_inter_chunk_timeout_seconds,
        stream_model_load_timeout_seconds=config.stream_model_load_timeout_seconds,
        storage=storage,
        supports_performance_stats=provider_type is ProviderType.LLAMA_SWAP,
        supports_llama_swap_config_readback=provider_type is ProviderType.LLAMA_SWAP,
        provider_type=provider_type,
        supports_litellm_catalog=(
            provider_type is ProviderType.OPENAI_COMPATIBLE
            if supports_litellm_catalog is None
            else supports_litellm_catalog
        ),
    )

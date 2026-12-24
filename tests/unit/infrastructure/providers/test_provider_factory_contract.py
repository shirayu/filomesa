"""Contract coverage for providers created from persisted configuration."""

from datetime import UTC, datetime
from inspect import signature
from unittest.mock import patch

import httpx2
import pytest

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.provider_preset import PROVIDER_PRESETS
from filomesa.infrastructure.providers.factory import create_llm_provider_from_config
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler


def _config(
    *, provider_type: str = "openai_compatible", base_url: str = "https://provider.example/v1"
) -> ProviderConfig:
    now = datetime.now(UTC)
    return ProviderConfig(
        id="provider-1",
        name="Provider",
        provider_type=provider_type,
        base_url=base_url,
        created_at=now,
        updated_at=now,
    )


def test_provider_config_timeout_database_default_is_sixty_seconds() -> None:
    from filomesa.infrastructure.database.config_models import ProviderConfig as ProviderConfigModel

    assert {
        field: ProviderConfigModel.model_fields[field].default
        for field in (
            "timeout_seconds",
            "stream_first_token_timeout_seconds",
            "stream_inter_chunk_timeout_seconds",
            "stream_model_load_timeout_seconds",
        )
    } == {
        "timeout_seconds": 60,
        "stream_first_token_timeout_seconds": 60,
        "stream_inter_chunk_timeout_seconds": 30,
        "stream_model_load_timeout_seconds": 120,
    }


def test_llama_swap_preset_urls_keep_their_existing_values() -> None:
    preset = next(preset for preset in PROVIDER_PRESETS if preset.provider_type == "llama_swap")

    assert preset.base_url == "http://localhost:9090/v1"
    assert preset.model_management_url == "http://localhost:9090"


def test_llama_cpp_preset_targets_default_server_without_management_url() -> None:
    preset = next(preset for preset in PROVIDER_PRESETS if preset.provider_type == "llama_cpp")

    assert preset.display_name_key == "llamaCpp"
    assert preset.base_url == "http://localhost:8080/v1"
    assert preset.model_management_url is None


def test_streaming_timeout_defaults_match_fixed_contract_values() -> None:
    provider_parameters = signature(OpenAICompatibleProvider).parameters
    handler_parameters = signature(StreamingChatHandler).parameters

    assert provider_parameters["stream_first_token_timeout_seconds"].default == 60
    assert provider_parameters["stream_inter_chunk_timeout_seconds"].default == 30
    assert provider_parameters["stream_model_load_timeout_seconds"].default == 120
    assert handler_parameters["first_token_timeout"].default == 60.0
    assert handler_parameters["inter_chunk_timeout"].default == 30.0
    assert handler_parameters["stream_model_load_timeout_seconds"].default == 120


@pytest.mark.asyncio
async def test_create_provider_from_config_rejects_unsupported_provider_type() -> None:
    httpx_client = httpx2.AsyncClient()
    try:
        with pytest.raises(AppException) as exc_info:
            create_llm_provider_from_config(
                _config(provider_type="unknown"), api_key="test-key", httpx_client=httpx_client
            )

        assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR
    finally:
        await httpx_client.aclose()


@pytest.mark.asyncio
async def test_create_provider_from_config_redacts_secrets_from_url_logs(caplog: pytest.LogCaptureFixture) -> None:
    httpx_client = httpx2.AsyncClient()
    api_key = "provider-api-key-sentinel"
    config = _config(base_url="https://user:pass@example.com/v1?api_key=url-secret#fragment-secret")
    try:
        with caplog.at_level("INFO", logger="filomesa.infrastructure.providers.factory"):
            with patch("filomesa.infrastructure.providers.factory.AsyncOpenAI") as openai_factory:
                provider = create_llm_provider_from_config(config, api_key=api_key, httpx_client=httpx_client)

        assert isinstance(provider, OpenAICompatibleProvider)
        openai_factory.assert_called_once()
        assert openai_factory.call_args.kwargs["base_url"] == config.base_url
        assert openai_factory.call_args.kwargs["api_key"] == api_key
        assert openai_factory.call_args.kwargs["max_retries"] == 2

        factory_records = [
            record for record in caplog.records if record.name == "filomesa.infrastructure.providers.factory"
        ]
        assert factory_records
        for secret in (api_key, "url-secret", "fragment-secret", "user:pass"):
            assert secret not in caplog.text
            assert all(secret not in record.getMessage() for record in factory_records)
        assert "base_url=https://example.com/v1" in caplog.text
    finally:
        await httpx_client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("base_url", "model_management_url", "expected_url"),
    [
        ("https://models.example/v1", None, "https://models.example"),
        ("https://models.example/v1", "https://management.example/root/", "https://management.example/root"),
    ],
)
async def test_llama_swap_provider_resolves_model_management_url(
    base_url: str,
    model_management_url: str | None,
    expected_url: str,
) -> None:
    httpx_client = httpx2.AsyncClient()
    config = _config(provider_type="llama_swap", base_url=base_url).model_copy(
        update={"model_management_url": model_management_url}
    )
    try:
        with patch("filomesa.infrastructure.providers.factory.AsyncOpenAI"):
            provider = create_llm_provider_from_config(config, api_key=None, httpx_client=httpx_client)

        assert isinstance(provider, OpenAICompatibleProvider)
        assert provider._model_manager._model_management_url == expected_url
        assert provider.supports_performance_stats is True
    finally:
        await httpx_client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("base_url", "expected_url"),
    [
        ("https://llama.example/v1", "https://llama.example/props"),
        ("https://llama.example/proxy/v1/", "https://llama.example/proxy/props"),
        ("https://llama.example", "https://llama.example/props"),
    ],
)
async def test_llama_cpp_provider_resolves_props_url(base_url: str, expected_url: str) -> None:
    httpx_client = httpx2.AsyncClient()
    try:
        with patch("filomesa.infrastructure.providers.factory.AsyncOpenAI"):
            provider = create_llm_provider_from_config(
                _config(provider_type="llama_cpp", base_url=base_url),
                api_key=None,
                httpx_client=httpx_client,
            )

        assert isinstance(provider, OpenAICompatibleProvider)
        assert provider._llama_cpp_props_client.url == expected_url
    finally:
        await httpx_client.aclose()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider_type", "expected_performance_stats", "expected_readback", "expected_catalog"),
    [
        ("openai_compatible", False, False, True),
        ("llama_swap", True, True, False),
        ("llama_cpp", False, False, False),
    ],
)
async def test_provider_factory_assigns_type_specific_capabilities(
    provider_type: str,
    expected_performance_stats: bool,
    expected_readback: bool,
    expected_catalog: bool,
) -> None:
    httpx_client = httpx2.AsyncClient()
    try:
        with patch("filomesa.infrastructure.providers.factory.AsyncOpenAI"):
            provider = create_llm_provider_from_config(
                _config(provider_type=provider_type), api_key=None, httpx_client=httpx_client
            )

        assert isinstance(provider, OpenAICompatibleProvider)
        assert provider.supports_performance_stats is expected_performance_stats
        assert provider.supports_llama_swap_config_readback is expected_readback
        assert provider.supports_litellm_catalog is expected_catalog
    finally:
        await httpx_client.aclose()

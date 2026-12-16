"""Literal expected-value table for provider-reported vision/audio capability wiring in `_qualify_model`."""

import pytest

from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.value_objects.model_metadata import (
    CapabilitySupport,
    LiteLLMCapabilitySignals,
    ModelCapabilities,
)
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from tests.unit.usecase.chat.test_list_models import (
    StubLiteLLMContextCatalog,
    _make_model,
    _make_use_case,
    _request,
)
from tests.unit.usecase.chat.test_list_models_with_provider_registry import StubProvider


def _capabilities(model: Model) -> ModelCapabilities:
    resolved: object = getattr(model, "capabilities", None)
    assert isinstance(resolved, ModelCapabilities)
    return resolved


class TestQualifyModelResolvesProviderReportedCapabilities:
    @pytest.mark.asyncio
    async def test_no_declaration_leaves_capabilities_unknown(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4")])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        capabilities = _capabilities(result.models[0])
        assert capabilities.image_input == CapabilitySupport.UNKNOWN
        assert capabilities.image_output == CapabilitySupport.UNKNOWN
        assert capabilities.audio_input == CapabilitySupport.UNKNOWN
        assert capabilities.audio_output == CapabilitySupport.UNKNOWN


class TestQualifyModelUsesLiteLLMCapabilityFallback:
    """The /api/models consumer uses provider-first LiteLLM capability fallback."""

    @pytest.mark.asyncio
    async def test_unknown_provider_capabilities_use_literal_litellm_values(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("vision-audio")], supports_litellm_catalog=True)
        catalog = StubLiteLLMContextCatalog(
            capabilities={
                "vision-audio": LiteLLMCapabilitySignals(
                    supports_vision=True,
                    supports_audio_input=False,
                    supports_audio_output=True,
                )
            }
        )
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        assert result.models[0].model_dump()["capabilities"] == {
            "image_input": CapabilitySupport.SUPPORTED,
            "image_output": CapabilitySupport.UNKNOWN,
            "audio_input": CapabilitySupport.UNSUPPORTED,
            "audio_output": CapabilitySupport.SUPPORTED,
            "reasoning": CapabilitySupport.UNKNOWN,
            "reasoning_efforts": None,
            "decision_output": CapabilitySupport.UNKNOWN,
            "embeddings": CapabilitySupport.UNKNOWN,
        }
        assert catalog.capability_lookups == ["vision-audio"]

    @pytest.mark.asyncio
    async def test_litellm_source_replaces_conflicting_pre_resolved_values(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        model = _make_model("provider-wins").model_copy(
            update={
                "capabilities": ModelCapabilities(
                    image_input=CapabilitySupport.SUPPORTED,
                    audio_input=CapabilitySupport.UNSUPPORTED,
                    audio_output=CapabilitySupport.UNKNOWN,
                )
            }
        )
        provider = StubProvider(models=[model], supports_litellm_catalog=True)
        catalog = StubLiteLLMContextCatalog(
            capabilities={
                "provider-wins": LiteLLMCapabilitySignals(
                    supports_vision=False,
                    supports_audio_input=True,
                    supports_audio_output=False,
                )
            }
        )
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        assert result.models[0].model_dump()["capabilities"] == {
            "image_input": CapabilitySupport.UNSUPPORTED,
            "image_output": CapabilitySupport.UNKNOWN,
            "audio_input": CapabilitySupport.SUPPORTED,
            "audio_output": CapabilitySupport.UNSUPPORTED,
            "reasoning": CapabilitySupport.UNKNOWN,
            "reasoning_efforts": None,
            "decision_output": CapabilitySupport.UNKNOWN,
            "embeddings": CapabilitySupport.UNKNOWN,
        }

    @pytest.mark.asyncio
    async def test_ineligible_provider_does_not_lookup_litellm_capabilities(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("vision-audio")], supports_litellm_catalog=False)
        catalog = StubLiteLLMContextCatalog(
            capabilities={"vision-audio": LiteLLMCapabilitySignals(supports_vision=True)}
        )
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        assert result.models[0].model_dump()["capabilities"] == {
            "image_input": CapabilitySupport.UNKNOWN,
            "image_output": CapabilitySupport.UNKNOWN,
            "audio_input": CapabilitySupport.UNKNOWN,
            "audio_output": CapabilitySupport.UNKNOWN,
            "reasoning": CapabilitySupport.UNKNOWN,
            "reasoning_efforts": None,
            "decision_output": CapabilitySupport.UNKNOWN,
            "embeddings": CapabilitySupport.UNKNOWN,
        }
        assert catalog.capability_lookups == []

    @pytest.mark.asyncio
    async def test_declared_image_input_modality_resolves_directionally(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4", architecture={"input_modalities": ["text", "image"]})])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        capabilities = _capabilities(result.models[0])
        assert capabilities.image_input == CapabilitySupport.SUPPORTED
        assert capabilities.image_output == CapabilitySupport.UNSUPPORTED
        assert capabilities.audio_input == CapabilitySupport.UNSUPPORTED
        assert capabilities.audio_output == CapabilitySupport.UNSUPPORTED

    @pytest.mark.asyncio
    async def test_llama_swap_embeddings_declaration_resolves_in_model_list(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        text_arch = {"input_modalities": ["text"], "output_modalities": ["text"]}
        provider = StubProvider(
            models=[
                _make_model("embed", architecture=text_arch, capabilities={"embeddings": True}),
                _make_model("chat", architecture=text_arch, capabilities={"embeddings": False}),
                _make_model("plain", architecture=text_arch),
            ]
        )
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        by_id = {str(model.id): _capabilities(model).embeddings for model in result.models}
        assert by_id == {
            "openai/embed": CapabilitySupport.SUPPORTED,
            "openai/chat": CapabilitySupport.UNSUPPORTED,
            "openai/plain": CapabilitySupport.UNKNOWN,
        }

    @pytest.mark.asyncio
    async def test_declared_non_image_input_modality_resolves_image_input_unsupported(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4", architecture={"input_modalities": ["text"]})])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        assert _capabilities(result.models[0]).image_input == CapabilitySupport.UNSUPPORTED

    @pytest.mark.asyncio
    async def test_audio_modality_resolves_audio_input_without_derived_flags(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(
            models=[
                _make_model(
                    "gpt-4",
                    architecture={"input_modalities": ["audio"], "output_modalities": ["text"]},
                    capabilities={"audio_transcriptions": False, "audio_speech": False},
                )
            ]
        )
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        capabilities = _capabilities(result.models[0])
        assert capabilities.audio_input == CapabilitySupport.SUPPORTED
        assert capabilities.audio_output == CapabilitySupport.UNSUPPORTED

    @pytest.mark.asyncio
    async def test_tools_only_declaration_leaves_all_directions_unknown(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4", capabilities={"function_calling": True})])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        capabilities = _capabilities(result.models[0])
        assert capabilities.image_input == CapabilitySupport.UNKNOWN
        assert capabilities.image_output == CapabilitySupport.UNKNOWN
        assert capabilities.audio_input == CapabilitySupport.UNKNOWN
        assert capabilities.audio_output == CapabilitySupport.UNKNOWN

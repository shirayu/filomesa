"""Literal expected-value table for raw provider payload normalization."""

import json
from pathlib import Path

import pytest

from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRecord
from filomesa.domain.value_objects.identifiers import ProviderModelId, TokenCount
from filomesa.domain.value_objects.model_metadata import (
    CapabilitySupport,
    LiteLLMCapabilitySignals,
    ModelCapabilities,
    ModelCapabilityResolution,
    resolve_model_capability_resolution,
)
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.usecase.chat.model_capability_signals import (
    extract_provider_capability_signals,
    extract_provider_model_attributes,
    resolve_model_capability_resolution_for_model,
)


def _model(**extensions: object) -> Model:
    model = Model(id="local/model-a", created=0, object="model", owned_by="test")
    return model.model_copy(update=extensions) if extensions else model


def test_missing_architecture_metadata_is_invalid_for_provider_resolution() -> None:
    signals = extract_provider_capability_signals(_model())

    assert signals.provider_metadata_valid is False
    assert signals.input_modalities == frozenset()
    assert signals.output_modalities == frozenset()


def test_non_dict_architecture_metadata_is_invalid_for_provider_resolution() -> None:
    signals = extract_provider_capability_signals(_model(architecture="not-a-dict"))

    assert signals.provider_metadata_valid is False
    assert signals.input_modalities == frozenset()
    assert signals.output_modalities == frozenset()


def test_valid_architecture_metadata_is_the_single_directional_source() -> None:
    signals = extract_provider_capability_signals(
        _model(architecture={"input_modalities": ["text", "image"], "output_modalities": ["text", "audio"]})
    )

    assert signals.provider_metadata_valid is True
    assert signals.input_modalities == frozenset({"text", "image"})
    assert signals.output_modalities == frozenset({"text", "audio"})


def test_llama_swap_reasoning_fixture_uses_only_supported_signal() -> None:
    fixture_path = Path(__file__).parents[3] / "fixtures" / "model_reasoning_display" / "llama_swap_model_response.json"
    model = Model.model_validate(json.loads(fixture_path.read_text(encoding="utf-8")))

    signals = extract_provider_capability_signals(model)

    assert signals.provider_metadata_valid is True
    assert signals.reasoning_supported is True
    assert not hasattr(signals, "reasoning_mode")


def test_llama_swap_upstream_effort_fixture_reaches_provider_signals() -> None:
    fixture_path = (
        Path(__file__).parents[3]
        / "fixtures"
        / "model_reasoning_display"
        / "llama_swap_reasoning_efforts_response.json"
    )
    model = Model.model_validate(json.loads(fixture_path.read_text(encoding="utf-8")))

    signals = extract_provider_capability_signals(model)

    assert signals.reasoning_supported is True
    assert signals.reasoning_efforts == ("none", "low", "medium", "high")


@pytest.mark.parametrize(
    ("reasoning_metadata", "expected_supported", "expected_efforts"),
    [
        ({"supported": True}, True, None),
        ({"supported": True, "efforts": []}, True, ()),
        ({"supported": True, "efforts": ["low", "medium", "high"]}, True, ("none", "low", "medium", "high")),
        ({"supported": True, "efforts": ["low", "low"]}, True, ("none", "low")),
        ({"supported": True, "efforts": ["minimal", "xhigh"]}, True, ("none", "minimal", "xhigh")),
        ({"supported": True, "efforts": ["low", "future"]}, True, ("none", "low")),
        ({"supported": True, "efforts": ["future"]}, True, None),
        ({"supported": False, "efforts": ["low"]}, False, None),
        ({"supported": True, "efforts": "low"}, True, None),
    ],
)
def test_llama_swap_reasoning_efforts_normalize_unknown_and_closed_values(
    reasoning_metadata: object,
    expected_supported: bool,
    expected_efforts: tuple[str, ...] | None,
) -> None:
    signals = extract_provider_capability_signals(
        _model(
            architecture={"input_modalities": ["text"]},
            meta={"llamaswap": {"reasoning": reasoning_metadata}},
        )
    )

    assert signals.reasoning_supported is expected_supported
    assert signals.reasoning_efforts == expected_efforts


@pytest.mark.parametrize(
    ("reasoning_supported", "reasoning", "expected_supported"),
    [
        (False, "off", False),
        (True, "off", True),
        ("true", "on", None),
        (False, "invalid", False),
        (None, None, None),
    ],
)
def test_reasoning_provider_fields_normalize_independently(
    reasoning_supported: object,
    reasoning: object,
    expected_supported: bool | None,
) -> None:
    signals = extract_provider_capability_signals(
        _model(
            architecture={"input_modalities": ["text"]},
            meta={"llamaswap": {"reasoning_supported": reasoning_supported, "reasoning": reasoning}},
        )
    )

    assert signals.reasoning_supported is expected_supported
    assert not hasattr(signals, "reasoning_mode")


@pytest.mark.parametrize(
    ("extensions", "expected_efforts"),
    [
        pytest.param(
            {
                "reasoning": {"mandatory": False, "supported_efforts": ["low", "high", "xhigh"]},
                "meta": {"llamaswap": {"reasoning": {"supported": True, "efforts": ["low", "high", "xhigh"]}}},
            },
            ("none", "low", "high", "xhigh"),
            id="llama-swap-qwen4-shape",
        ),
        pytest.param({"reasoning": {"supported_efforts": ["low"]}}, ("none", "low"), id="standard-block"),
        pytest.param(
            {"reasoning_options": [{"type": "effort", "values": ["low"]}]}, ("none", "low"), id="effort-option"
        ),
        pytest.param({"reasoning": {"supported_efforts": ["low", "none"]}}, ("low", "none"), id="already-declared"),
        pytest.param({"reasoning": {"mandatory": True, "supported_efforts": ["low"]}}, ("low",), id="mandatory"),
        pytest.param(
            {
                "reasoning": {"mandatory": True},
                "meta": {"llamaswap": {"reasoning": {"efforts": ["low"]}}},
            },
            ("low",),
            id="mandatory-standard-block-with-llama-swap-efforts",
        ),
        pytest.param(
            {"meta": {"llamaswap": {"reasoning": {"mandatory": True, "efforts": ["low"]}}}},
            ("low",),
            id="mandatory-llama-swap",
        ),
        pytest.param({"reasoning": {"supported_efforts": []}}, (), id="empty-list"),
    ],
)
def test_declared_efforts_offer_none_unless_reasoning_is_mandatory(
    extensions: dict[str, object],
    expected_efforts: tuple[str, ...],
) -> None:
    signals = extract_provider_capability_signals(_model(**extensions))

    assert signals.reasoning_efforts == expected_efforts


def test_missing_modality_lists_remain_valid_and_empty() -> None:
    signals = extract_provider_capability_signals(_model(architecture={"input_modalities": []}))

    assert signals.provider_metadata_valid is True
    assert signals.input_modalities == frozenset()
    assert signals.output_modalities == frozenset()


def test_modality_list_with_non_string_entries_invalidates_the_whole_metadata() -> None:
    signals = extract_provider_capability_signals(_model(architecture={"input_modalities": ["text", 1, None]}))

    assert signals.provider_metadata_valid is False
    assert signals.input_modalities == frozenset()
    assert signals.output_modalities == frozenset()


def test_derived_audio_flags_do_not_change_provider_signals() -> None:
    without_flags = extract_provider_capability_signals(
        _model(architecture={"input_modalities": ["audio"], "output_modalities": ["text"]})
    )
    with_flags = extract_provider_capability_signals(
        _model(
            architecture={"input_modalities": ["audio"], "output_modalities": ["text"]},
            capabilities={"audio_transcriptions": True, "audio_speech": True},
        )
    )

    assert with_flags == without_flags


@pytest.mark.parametrize(
    ("meta", "expected"),
    [
        (
            {"llamaswap": {"model_family": "gemma-4", "estimated_vram_bytes": 30_494_267_802}},
            {"model_family": "gemma-4", "estimated_vram_bytes": 30_494_267_802, "file_size_bytes": None},
        ),
        (
            {"llamaswap": {"type": "llama", "aliases": ["gemma"]}},
            {"model_family": None, "estimated_vram_bytes": None, "file_size_bytes": None},
        ),
        ({}, {"model_family": None, "estimated_vram_bytes": None, "file_size_bytes": None}),
        (
            {"llamaswap": {"model_family": "", "estimated_vram_bytes": 0}},
            {"model_family": None, "estimated_vram_bytes": None, "file_size_bytes": None},
        ),
        (
            {"llamaswap": {"model_family": 42, "estimated_vram_bytes": "30494267802"}},
            {"model_family": None, "estimated_vram_bytes": None, "file_size_bytes": None},
        ),
        (
            {"llamaswap": {"model_family": "gemma", "estimated_vram_bytes": float("inf")}},
            {"model_family": "gemma", "estimated_vram_bytes": None, "file_size_bytes": None},
        ),
        (
            {"llamaswap": {"model_family": "   "}},
            {"model_family": None, "estimated_vram_bytes": None, "file_size_bytes": None},
        ),
        (
            {"llamaswap": {"model_family": "gemma-4", "file_size_bytes": 29_293_776_896}},
            {"model_family": "gemma-4", "estimated_vram_bytes": None, "file_size_bytes": 29_293_776_896},
        ),
        (
            {"llamaswap": {"file_size_bytes": float("inf")}},
            {"model_family": None, "estimated_vram_bytes": None, "file_size_bytes": None},
        ),
    ],
)
def test_llama_swap_metadata_is_normalized_to_provider_model_attributes(
    meta: dict[str, object], expected: dict[str, object]
) -> None:
    attributes = extract_provider_model_attributes(_model(meta=meta))

    assert attributes.model_dump() == expected


class _CapabilityLookupStub:
    def __init__(self) -> None:
        self.lookups: list[ProviderModelId] = []

    async def get_max_input_tokens(self, provider_local_id: ProviderModelId) -> TokenCount | None:
        del provider_local_id
        return None

    async def get_capabilities(self, provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals | None:
        self.lookups.append(provider_local_id)
        return None

    def set_fetch_url(self, fetch_url: str) -> None:
        del fetch_url

    def set_ttl_seconds(self, ttl_seconds: int) -> None:
        del ttl_seconds

    def restore_persisted_cache(self, record: LiteLLMCatalogCacheRecord | None) -> None:
        del record

    def get_persistence_candidate(self) -> LiteLLMCatalogCacheRecord | None:
        return None

    def mark_persistence_saved(self, record: LiteLLMCatalogCacheRecord) -> None:
        del record


@pytest.mark.asyncio
async def test_fully_resolved_provider_capabilities_skip_litellm_fallback() -> None:
    capabilities = ModelCapabilities(
        image_input=CapabilitySupport.SUPPORTED,
        image_output=CapabilitySupport.UNSUPPORTED,
        audio_input=CapabilitySupport.UNSUPPORTED,
        audio_output=CapabilitySupport.SUPPORTED,
    )
    catalog = _CapabilityLookupStub()

    model = _model(
        architecture={"input_modalities": ["text"], "output_modalities": ["text"]},
        capabilities=capabilities,
    )
    resolved = await resolve_model_capability_resolution_for_model(
        model,
        provider_local_id="model-a",
        catalog_eligible=True,
        litellm_catalog=catalog,
    )

    assert resolved.capabilities == ModelCapabilities(
        image_input=CapabilitySupport.UNSUPPORTED,
        image_output=CapabilitySupport.UNSUPPORTED,
        audio_input=CapabilitySupport.UNSUPPORTED,
        audio_output=CapabilitySupport.UNSUPPORTED,
        decision_output=CapabilitySupport.UNSUPPORTED,
    )
    assert catalog.lookups == []


@pytest.mark.asyncio
async def test_stored_capability_resolution_is_reused_without_lookup() -> None:
    stored = ModelCapabilityResolution(
        capabilities=ModelCapabilities(
            image_input=CapabilitySupport.SUPPORTED,
            reasoning=CapabilitySupport.SUPPORTED,
        ),
        provider_metadata_valid=True,
    )
    catalog = _CapabilityLookupStub()

    result = await resolve_model_capability_resolution_for_model(
        _model(architecture="malformed", capability_resolution=stored),
        provider_local_id="model-a",
        catalog_eligible=True,
        litellm_catalog=catalog,
    )

    assert result == stored
    assert catalog.lookups == []


@pytest.mark.asyncio
async def test_valid_provider_metadata_keeps_reasoning_unknown_without_litellm_lookup() -> None:
    catalog = _CapabilityLookupStub()

    resolution = await resolve_model_capability_resolution_for_model(
        _model(architecture={"input_modalities": ["text"]}),
        provider_local_id="model-a",
        catalog_eligible=True,
        litellm_catalog=catalog,
    )

    assert resolution.capabilities.reasoning is CapabilitySupport.UNKNOWN
    assert catalog.lookups == []


@pytest.mark.asyncio
async def test_provider_reasoning_metadata_wins_over_litellm_fallback() -> None:
    catalog = _CapabilityLookupStub()

    async def get_capabilities(provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals:
        catalog.lookups.append(provider_local_id)
        return LiteLLMCapabilitySignals(supports_reasoning=False)

    catalog.get_capabilities = get_capabilities
    resolved = await resolve_model_capability_resolution_for_model(
        _model(meta={"llamaswap": {"reasoning": {"supported": True, "efforts": ["low", "high"]}}}),
        provider_local_id="model-a",
        catalog_eligible=True,
        litellm_catalog=catalog,
    )

    assert resolved.capabilities.reasoning is CapabilitySupport.SUPPORTED
    assert resolved.capabilities.reasoning_efforts == ("none", "low", "high")
    assert catalog.lookups == ["model-a"]


def test_standard_llama_swap_reasoning_response_fields_are_normalized() -> None:
    signals = extract_provider_capability_signals(
        _model(
            reasoning={"supported_efforts": ["medium", "xhigh"]},
            reasoning_options=[{"type": "effort", "values": ["low"]}],
        )
    )

    assert signals.reasoning_supported is True
    assert signals.reasoning_efforts == ("none", "medium", "xhigh")


@pytest.mark.parametrize(
    ("reasoning_options", "expected_supported", "expected_efforts"),
    [
        ([{"type": "effort", "values": ["low", "high"]}], True, ("none", "low", "high")),
        ([{"type": "other", "values": ["low"]}], None, None),
        ([{"type": "effort", "values": ["future"]}], True, None),
        ([{"type": 1}, {"type": "effort"}], True, None),
        ([], None, None),
    ],
)
def test_reasoning_effort_options_are_normalized(
    reasoning_options: object,
    expected_supported: bool | None,
    expected_efforts: tuple[str, ...] | None,
) -> None:
    signals = extract_provider_capability_signals(
        _model(architecture={"input_modalities": ["text"]}, reasoning_options=reasoning_options)
    )

    assert signals.reasoning_supported is expected_supported
    assert signals.reasoning_efforts == expected_efforts


@pytest.mark.asyncio
async def test_provider_invalidity_selects_litellm_as_the_only_capability_source() -> None:
    catalog = _CapabilityLookupStub()
    litellm_signals = LiteLLMCapabilitySignals(
        supports_vision=False,
        supports_audio_input=True,
        supports_audio_output=False,
        supports_reasoning=True,
    )

    async def get_capabilities(provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals:
        catalog.lookups.append(provider_local_id)
        return litellm_signals

    catalog.get_capabilities = get_capabilities

    resolution = await resolve_model_capability_resolution_for_model(
        _model(capabilities=ModelCapabilities(image_input=CapabilitySupport.SUPPORTED)),
        provider_local_id="model-a",
        catalog_eligible=True,
        litellm_catalog=catalog,
    )

    assert resolution.capabilities == ModelCapabilities(
        image_input=CapabilitySupport.UNSUPPORTED,
        image_output=CapabilitySupport.UNKNOWN,
        audio_input=CapabilitySupport.SUPPORTED,
        audio_output=CapabilitySupport.UNSUPPORTED,
        reasoning=CapabilitySupport.SUPPORTED,
    )
    assert catalog.lookups == ["model-a"]


@pytest.mark.parametrize(
    ("raw_capabilities", "expected_signal", "expected_support"),
    [
        ({"embeddings": True}, True, CapabilitySupport.SUPPORTED),
        ({"embeddings": False}, False, CapabilitySupport.UNSUPPORTED),
        ({}, None, CapabilitySupport.UNKNOWN),
        ({"embeddings": None}, None, CapabilitySupport.UNKNOWN),
        ({"embeddings": "true"}, None, CapabilitySupport.UNKNOWN),
        ({"embeddings": 1}, None, CapabilitySupport.UNKNOWN),
        ("embeddings", None, CapabilitySupport.UNKNOWN),
    ],
)
def test_embeddings_capability_accepts_only_literal_booleans(
    raw_capabilities: object, expected_signal: bool | None, expected_support: CapabilitySupport
) -> None:
    model = _model(
        architecture={"input_modalities": ["text"], "output_modalities": ["text"]},
        capabilities=raw_capabilities,
    )

    signals = extract_provider_capability_signals(model)

    assert signals.embeddings_supported is expected_signal
    resolved = resolve_model_capability_resolution(provider_signals=signals)
    assert resolved.capabilities.embeddings is expected_support


def test_embeddings_capability_is_absent_when_model_declares_no_capabilities() -> None:
    signals = extract_provider_capability_signals(_model())

    assert signals.embeddings_supported is None


@pytest.mark.asyncio
async def test_embeddings_declaration_survives_invalid_architecture_and_litellm_fallback() -> None:
    catalog = _CapabilityLookupStub()

    resolution = await resolve_model_capability_resolution_for_model(
        _model(capabilities={"embeddings": True}),
        provider_local_id="model-a",
        catalog_eligible=True,
        litellm_catalog=catalog,
    )

    assert resolution.provider_metadata_valid is False
    assert resolution.capabilities.embeddings is CapabilitySupport.SUPPORTED

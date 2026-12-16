import pytest

from filomesa.domain.value_objects.model_metadata import (
    CapabilitySupport,
    ContextWindowSource,
    InputLimitSource,
    LiteLLMCapabilitySignals,
    ModelCapabilities,
    ProviderCapabilitySignals,
    resolve_capabilities_from_litellm,
    resolve_context_window_tokens,
    resolve_input_limit_tokens,
    resolve_model_capabilities,
    resolve_model_capability_resolution,
)


def test_model_capabilities_default_to_unknown() -> None:
    capabilities = ModelCapabilities()

    assert capabilities.image_input == CapabilitySupport.UNKNOWN
    assert capabilities.image_output == CapabilitySupport.UNKNOWN
    assert capabilities.audio_input == CapabilitySupport.UNKNOWN
    assert capabilities.audio_output == CapabilitySupport.UNKNOWN
    assert capabilities.reasoning == CapabilitySupport.UNKNOWN
    assert capabilities.reasoning_efforts is None
    assert capabilities.decision_output == CapabilitySupport.UNKNOWN


def test_resolve_model_capabilities_without_signals_is_fully_unknown() -> None:
    capabilities = resolve_model_capabilities()

    assert capabilities.image_input == CapabilitySupport.UNKNOWN
    assert capabilities.image_output == CapabilitySupport.UNKNOWN
    assert capabilities.audio_input == CapabilitySupport.UNKNOWN
    assert capabilities.audio_output == CapabilitySupport.UNKNOWN


def test_resolve_model_capabilities_with_none_signals_is_fully_unknown() -> None:
    capabilities = resolve_model_capabilities(None)

    assert capabilities.image_input == CapabilitySupport.UNKNOWN
    assert capabilities.image_output == CapabilitySupport.UNKNOWN
    assert capabilities.audio_input == CapabilitySupport.UNKNOWN
    assert capabilities.audio_output == CapabilitySupport.UNKNOWN


@pytest.mark.parametrize(
    ("signals", "expected"),
    [
        pytest.param(
            ProviderCapabilitySignals(provider_metadata_valid=True, output_modalities=frozenset({"decisions"})),
            CapabilitySupport.SUPPORTED,
            id="decisions-only",
        ),
        pytest.param(
            ProviderCapabilitySignals(provider_metadata_valid=True, output_modalities=frozenset({"text"})),
            CapabilitySupport.UNSUPPORTED,
            id="text-model",
        ),
        pytest.param(
            ProviderCapabilitySignals(provider_metadata_valid=True, input_modalities=frozenset({"decisions"})),
            CapabilitySupport.UNSUPPORTED,
            id="decisions-as-input-is-not-output",
        ),
        pytest.param(
            ProviderCapabilitySignals(provider_metadata_valid=False, output_modalities=frozenset({"decisions"})),
            CapabilitySupport.UNKNOWN,
            id="invalid-metadata-is-unknown",
        ),
    ],
)
def test_decision_output_is_resolved_only_from_decisions_output_modality(
    signals: ProviderCapabilitySignals, expected: CapabilitySupport
) -> None:
    assert resolve_model_capabilities(signals).decision_output == expected


def test_litellm_fallback_never_declares_decision_output() -> None:
    capabilities = resolve_capabilities_from_litellm(LiteLLMCapabilitySignals(supports_vision=True))

    assert capabilities.decision_output == CapabilitySupport.UNKNOWN


class TestResolveModelCapabilitiesFromSignals:
    """Literal expected-value table for vision/audio resolution from provider-neutral signals.

    Each case corresponds to the field-correspondence mapping in the checked-in
    llama-swap schema snapshot, derived independently from llama-swap's
    ``renderCapabilities`` (see ``config/schema/llama-swap-models.gen.json``'s
    ``rendererOutput`` defs).
    """

    @pytest.mark.parametrize(
        ("signals", "expected_vision"),
        [
            pytest.param(ProviderCapabilitySignals(), CapabilitySupport.UNKNOWN, id="vision-undeclared-is-unknown"),
            pytest.param(
                ProviderCapabilitySignals(provider_metadata_valid=True, input_modalities=frozenset({"text"})),
                CapabilitySupport.UNSUPPORTED,
                id="vision-declared-without-image-is-unsupported",
            ),
            pytest.param(
                ProviderCapabilitySignals(provider_metadata_valid=True, input_modalities=frozenset()),
                CapabilitySupport.UNSUPPORTED,
                id="vision-declared-empty-is-unsupported",
            ),
            pytest.param(
                ProviderCapabilitySignals(provider_metadata_valid=True, input_modalities=frozenset({"text", "image"})),
                CapabilitySupport.SUPPORTED,
                id="vision-declared-with-image-is-supported",
            ),
        ],
    )
    def test_vision(self, signals: ProviderCapabilitySignals, expected_vision: CapabilitySupport) -> None:
        assert resolve_model_capabilities(signals).image_input == expected_vision

    @pytest.mark.parametrize(
        ("signals", "expected_audio_input", "expected_audio_output"),
        [
            pytest.param(
                ProviderCapabilitySignals(),
                CapabilitySupport.UNKNOWN,
                CapabilitySupport.UNKNOWN,
                id="both-modalities-undeclared-is-unknown",
            ),
            pytest.param(
                ProviderCapabilitySignals(
                    provider_metadata_valid=True,
                    input_modalities=frozenset({"audio"}),
                    output_modalities=frozenset({"text"}),
                ),
                CapabilitySupport.SUPPORTED,
                CapabilitySupport.UNSUPPORTED,
                id="audio-transcriptions-true-is-audio-input-supported",
            ),
            pytest.param(
                ProviderCapabilitySignals(
                    provider_metadata_valid=True,
                    input_modalities=frozenset({"text"}),
                    output_modalities=frozenset({"audio"}),
                ),
                CapabilitySupport.UNSUPPORTED,
                CapabilitySupport.SUPPORTED,
                id="audio-speech-true-is-audio-output-supported",
            ),
            pytest.param(
                ProviderCapabilitySignals(
                    provider_metadata_valid=True,
                    input_modalities=frozenset({"text"}),
                    output_modalities=frozenset({"text"}),
                ),
                CapabilitySupport.UNSUPPORTED,
                CapabilitySupport.UNSUPPORTED,
                id="both-declared-non-empty-without-audio-signal-is-unsupported",
            ),
            pytest.param(
                ProviderCapabilitySignals(
                    provider_metadata_valid=True,
                    input_modalities=frozenset({"text"}),
                ),
                CapabilitySupport.UNSUPPORTED,
                CapabilitySupport.UNSUPPORTED,
                id="missing-output-list-is-an-empty-provider-source",
            ),
            pytest.param(
                ProviderCapabilitySignals(
                    provider_metadata_valid=True,
                    input_modalities=frozenset(),
                    output_modalities=frozenset({"text"}),
                ),
                CapabilitySupport.UNSUPPORTED,
                CapabilitySupport.UNSUPPORTED,
                id="empty-input-list-is-provider-unsupported",
            ),
            pytest.param(
                ProviderCapabilitySignals(
                    provider_metadata_valid=True,
                    input_modalities=frozenset({"text"}),
                    output_modalities=frozenset({"text"}),
                ),
                CapabilitySupport.UNSUPPORTED,
                CapabilitySupport.UNSUPPORTED,
                id="tools-only-style-declaration-without-modality-support-is-unsupported",
            ),
        ],
    )
    def test_audio(
        self,
        signals: ProviderCapabilitySignals,
        expected_audio_input: CapabilitySupport,
        expected_audio_output: CapabilitySupport,
    ) -> None:
        resolved = resolve_model_capabilities(signals)
        assert resolved.audio_input == expected_audio_input
        assert resolved.audio_output == expected_audio_output

    @pytest.mark.parametrize(
        ("signals", "expected_support"),
        [
            pytest.param(
                ProviderCapabilitySignals(provider_metadata_valid=True, reasoning_supported=True),
                CapabilitySupport.SUPPORTED,
                id="provider-on",
            ),
            pytest.param(
                ProviderCapabilitySignals(provider_metadata_valid=True, reasoning_supported=False),
                CapabilitySupport.UNSUPPORTED,
                id="provider-off",
            ),
            pytest.param(
                ProviderCapabilitySignals(provider_metadata_valid=True),
                CapabilitySupport.UNKNOWN,
                id="missing-support-does-not-imply-support",
            ),
        ],
    )
    def test_reasoning_signals_are_resolved_independently(
        self,
        signals: ProviderCapabilitySignals,
        expected_support: CapabilitySupport,
    ) -> None:
        resolution = resolve_model_capability_resolution(provider_signals=signals)

        assert resolution.capabilities.reasoning == expected_support

    def test_provider_reasoning_declaration_overrides_litellm_reasoning_fallback(self) -> None:
        resolution = resolve_model_capability_resolution(
            provider_signals=ProviderCapabilitySignals(
                reasoning_supported=True,
                reasoning_efforts=(),
            ),
            litellm_signals=LiteLLMCapabilitySignals(supports_reasoning=False),
        )

        assert resolution.capabilities.reasoning is CapabilitySupport.SUPPORTED
        assert resolution.capabilities.reasoning_efforts == ()


class TestResolveCapabilitiesWithLiteLLMFallback:
    """Literal expected-value table for provider-first, per-capability fallback."""

    @pytest.mark.parametrize(
        ("provider", "catalog", "expected"),
        [
            pytest.param(
                ModelCapabilities(),
                LiteLLMCapabilitySignals(supports_vision=True, supports_audio_input=False, supports_audio_output=True),
                ModelCapabilities(
                    image_input=CapabilitySupport.SUPPORTED,
                    image_output=CapabilitySupport.UNKNOWN,
                    audio_input=CapabilitySupport.UNSUPPORTED,
                    audio_output=CapabilitySupport.SUPPORTED,
                ),
                id="unknown-provider-values-use-true-and-false-catalog-declarations",
            ),
            pytest.param(
                ModelCapabilities(),
                LiteLLMCapabilitySignals(),
                ModelCapabilities(),
                id="missing-catalog-flags-stay-unknown",
            ),
            pytest.param(
                ModelCapabilities(image_input=CapabilitySupport.SUPPORTED, audio_input=CapabilitySupport.UNSUPPORTED),
                LiteLLMCapabilitySignals(supports_vision=False, supports_audio_input=True, supports_audio_output=False),
                ModelCapabilities(
                    image_input=CapabilitySupport.UNSUPPORTED,
                    image_output=CapabilitySupport.UNKNOWN,
                    audio_input=CapabilitySupport.SUPPORTED,
                    audio_output=CapabilitySupport.UNSUPPORTED,
                ),
                id="litellm-source-replaces-provider-values-as-a-whole",
            ),
            pytest.param(
                ModelCapabilities(),
                None,
                ModelCapabilities(),
                id="catalog-miss-keeps-provider-result",
            ),
        ],
    )
    def test_resolves_expected_capability_states(
        self,
        provider: ModelCapabilities,
        catalog: LiteLLMCapabilitySignals | None,
        expected: ModelCapabilities,
    ) -> None:
        assert resolve_capabilities_from_litellm(catalog) == expected


class TestResolveContextWindowTokens:
    """Literal expected-value table for context window source precedence and upstream validation."""

    @pytest.mark.parametrize(
        ("provider_context_length", "configured_overrides", "expected_tokens", "expected_source"),
        [
            pytest.param(32000, {}, 32000, ContextWindowSource.PROVIDER_REPORTED, id="positive-int-provider-reported"),
            pytest.param(None, {}, None, None, id="missing-upstream-value-is-unknown"),
            pytest.param(True, {}, None, None, id="bool-true-is-unknown-not-1"),
            pytest.param(False, {}, None, None, id="bool-false-is-unknown-not-0"),
            pytest.param(0, {}, None, None, id="zero-is-unknown"),
            pytest.param(-1, {}, None, None, id="negative-is-unknown"),
            pytest.param(1.5, {}, None, None, id="non-integer-is-unknown"),
            pytest.param("32000", {}, None, None, id="string-is-unknown"),
            pytest.param(
                32000,
                {"openai/model-a": 8000},
                8000,
                ContextWindowSource.CONFIGURED,
                id="configured-override-takes-precedence-over-provider-reported",
            ),
            pytest.param(
                None,
                {"openai/model-a": 8000},
                8000,
                ContextWindowSource.CONFIGURED,
                id="configured-override-used-when-provider-value-missing",
            ),
            pytest.param(
                32000,
                {"openai/other-model": 8000},
                32000,
                ContextWindowSource.PROVIDER_REPORTED,
                id="override-for-different-model-id-does-not-apply",
            ),
        ],
    )
    def test_resolves_expected_value_and_source(
        self,
        provider_context_length: object,
        configured_overrides: dict[str, int],
        expected_tokens: int | None,
        expected_source: ContextWindowSource | None,
    ) -> None:
        tokens, source = resolve_context_window_tokens(
            wire_model_id="openai/model-a",
            provider_context_length=provider_context_length,
            configured_overrides=configured_overrides,
        )

        assert tokens == expected_tokens
        assert source == expected_source


class TestResolveInputLimitTokens:
    """Literal expected-value table for input-limit source resolution and upstream validation."""

    @pytest.mark.parametrize(
        ("litellm_catalog_max_input_tokens", "expected_tokens", "expected_source"),
        [
            pytest.param(128000, 128000, InputLimitSource.LITELLM_CATALOG, id="positive-int-litellm-catalog"),
            pytest.param(None, None, None, id="no-catalog-candidate-is-unknown"),
            pytest.param(True, None, None, id="bool-true-is-unknown-not-1"),
            pytest.param(False, None, None, id="bool-false-is-unknown-not-0"),
            pytest.param(0, None, None, id="zero-is-unknown"),
            pytest.param(-1, None, None, id="negative-is-unknown"),
            pytest.param(1.5, None, None, id="non-integer-is-unknown"),
            pytest.param("128000", None, None, id="string-is-unknown"),
        ],
    )
    def test_resolves_expected_value_and_source(
        self,
        litellm_catalog_max_input_tokens: object,
        expected_tokens: int | None,
        expected_source: InputLimitSource | None,
    ) -> None:
        tokens, source = resolve_input_limit_tokens(
            litellm_catalog_max_input_tokens=litellm_catalog_max_input_tokens,
        )

        assert tokens == expected_tokens
        assert source == expected_source

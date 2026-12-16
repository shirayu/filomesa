"""Model metadata and capability contract."""

from enum import StrEnum
from typing import Final

from pydantic import BaseModel, ConfigDict, Field, field_validator

from filomesa.domain.value_objects.identifiers import TokenCount, WireModelId
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort

DECISION_OUTPUT_MODALITY: Final = "decisions"


class CapabilitySupport(StrEnum):
    """Support state for a model capability."""

    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class ModelCapabilities(BaseModel):
    """Capability contract exposed by model list APIs.

    A null ``reasoning_efforts`` value means the provider has no usable
    declaration, while an empty array means reasoning is supported but no
    effort value is accepted. Values are restricted to the public
    ``ReasoningEffort`` vocabulary; unknown upstream strings are discarded.
    """

    model_config = ConfigDict(frozen=True)

    image_input: CapabilitySupport = CapabilitySupport.UNKNOWN
    image_output: CapabilitySupport = CapabilitySupport.UNKNOWN
    audio_input: CapabilitySupport = CapabilitySupport.UNKNOWN
    audio_output: CapabilitySupport = CapabilitySupport.UNKNOWN
    reasoning: CapabilitySupport = CapabilitySupport.UNKNOWN
    reasoning_efforts: tuple[ReasoningEffort, ...] | None = None
    decision_output: CapabilitySupport = CapabilitySupport.UNKNOWN
    embeddings: CapabilitySupport = CapabilitySupport.UNKNOWN


class ProviderCapabilitySignals(BaseModel):
    """Provider-neutral capability signals normalized from raw upstream extensions.

    Callers outside the domain layer are responsible for translating
    provider-specific payload shapes (for example llama-swap's architecture,
    capabilities, and reasoning metadata) into this contract.
    The domain resolver only ever sees these normalized signals, never
    provider-specific dict keys.
    """

    model_config = ConfigDict(frozen=True)

    provider_metadata_valid: bool = False
    input_modalities: frozenset[str] = frozenset()
    output_modalities: frozenset[str] = frozenset()
    reasoning_supported: bool | None = None
    reasoning_efforts: tuple[ReasoningEffort, ...] | None = None
    embeddings_supported: bool | None = None


class LiteLLMCapabilitySignals(BaseModel):
    """Provider-neutral snapshot of the capability flags one LiteLLM catalog entry declares.

    Carries only the four optional boolean capability declarations of the
    catalog entry schema (``supports_vision``, ``supports_audio_input``,
    ``supports_audio_output``, ``supports_reasoning``; see
    ``config/schema/litellm-model-prices.gen.json``
    for the field-name source of truth). ``None`` means the catalog made no
    declaration for that capability (flag missing, entry missing, or value
    invalid) and is never a claim of non-support; only an explicit ``false``
    is. The domain resolver accepts only this typed snapshot, never raw
    catalog dicts or key shapes.
    """

    model_config = ConfigDict(frozen=True)

    supports_vision: bool | None = None
    supports_audio_input: bool | None = None
    supports_audio_output: bool | None = None
    supports_reasoning: bool | None = None

    @field_validator(
        "supports_vision", "supports_audio_input", "supports_audio_output", "supports_reasoning", mode="before"
    )
    @classmethod
    def _normalize_invalid_flag(cls, value: object) -> object:
        """Keep only literal booleans; invalid persisted values remain undeclared."""
        return value if type(value) is bool else None


class ModelCapabilityResolution(BaseModel):
    """Resolved capability values together with the selected source provenance."""

    model_config = ConfigDict(frozen=True)

    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    provider_metadata_valid: bool = False


def resolve_model_capabilities(signals: ProviderCapabilitySignals | None = None) -> ModelCapabilities:
    """Resolve all directions from one valid provider metadata source."""
    if signals is None or not signals.provider_metadata_valid:
        return ModelCapabilities()
    return ModelCapabilities(
        image_input=_resolve_modality(signals.input_modalities, "image"),
        image_output=_resolve_modality(signals.output_modalities, "image"),
        audio_input=_resolve_modality(signals.input_modalities, "audio"),
        audio_output=_resolve_modality(signals.output_modalities, "audio"),
        reasoning=_resolve_boolean_signal(signals.reasoning_supported),
        reasoning_efforts=signals.reasoning_efforts,
        decision_output=_resolve_modality(signals.output_modalities, DECISION_OUTPUT_MODALITY),
        embeddings=_resolve_boolean_signal(signals.embeddings_supported),
    )


def resolve_model_capability_resolution(
    *,
    provider_signals: ProviderCapabilitySignals | None = None,
    litellm_signals: LiteLLMCapabilitySignals | None = None,
) -> ModelCapabilityResolution:
    """Select one source and resolve every published capability from it."""
    provider_valid = provider_signals is not None and provider_signals.provider_metadata_valid
    if provider_valid:
        return ModelCapabilityResolution(
            capabilities=resolve_model_capabilities(provider_signals),
            provider_metadata_valid=True,
        )
    # `embeddings` is a distinct upstream declaration, not part of the architecture-or-LiteLLM
    # whole-source choice, so it survives invalid architecture metadata.
    embeddings = _resolve_boolean_signal(provider_signals.embeddings_supported if provider_signals else None)
    fallback_capabilities = resolve_capabilities_from_litellm(litellm_signals)
    reasoning = _resolve_boolean_signal(provider_signals.reasoning_supported if provider_signals else None)
    return ModelCapabilityResolution(
        capabilities=fallback_capabilities.model_copy(
            update={
                "reasoning": reasoning if reasoning != CapabilitySupport.UNKNOWN else fallback_capabilities.reasoning,
                "reasoning_efforts": provider_signals.reasoning_efforts if provider_signals else None,
                "embeddings": embeddings,
            }
        ),
        provider_metadata_valid=False,
    )


def _resolve_modality(modalities: frozenset[str], modality: str) -> CapabilitySupport:
    return CapabilitySupport.SUPPORTED if modality in modalities else CapabilitySupport.UNSUPPORTED


def resolve_capabilities_from_litellm(litellm_signals: LiteLLMCapabilitySignals | None) -> ModelCapabilities:
    """Resolve all capability directions from the LiteLLM fallback source.

    This function is used only after provider metadata was found to be absent
    or malformed. The provider result is not consulted for individual fields;
    LiteLLM is the sole source for this resolution, and image output remains
    unknown because LiteLLM has no corresponding declaration.

    Absent signals (``None``, e.g. a catalog miss or an ineligible provider)
    leave every capability unknown.
    """
    if litellm_signals is None:
        return ModelCapabilities()
    return ModelCapabilities(
        image_input=_resolve_boolean_signal(litellm_signals.supports_vision),
        audio_input=_resolve_boolean_signal(litellm_signals.supports_audio_input),
        audio_output=_resolve_boolean_signal(litellm_signals.supports_audio_output),
        reasoning=_resolve_boolean_signal(litellm_signals.supports_reasoning),
    )


def _resolve_boolean_signal(value: bool | None) -> CapabilitySupport:
    if value is None:
        return CapabilitySupport.UNKNOWN
    return CapabilitySupport.SUPPORTED if value else CapabilitySupport.UNSUPPORTED


class ContextWindowSource(StrEnum):
    """Provenance of a resolved real context-window value."""

    CONFIGURED = "configured"
    PROVIDER_REPORTED = "provider_reported"


class InputLimitSource(StrEnum):
    """Provenance of a resolved input-limit value.

    Input limit is a distinct concept from the real context window: it is a
    fallback ceiling on prompt size, not a claim about how much of the
    context window is actually usable.
    """

    LITELLM_CATALOG = "litellm_catalog"


def _resolve_positive_int(value: object) -> TokenCount | None:
    """Normalize an untrusted upstream extension value to a positive TokenCount or None.

    ``bool`` is an ``int`` subclass in Python, so it is rejected explicitly before
    the ``int`` check; Pydantic's ``int`` type constraint alone would accept it.
    """
    if isinstance(value, bool):
        return None
    if not isinstance(value, int):
        return None
    if value <= 0:
        return None
    return value


def resolve_context_window_tokens(
    *,
    wire_model_id: WireModelId,
    provider_context_length: object,
    configured_overrides: dict[WireModelId, TokenCount],
) -> tuple[TokenCount | None, ContextWindowSource | None]:
    """Resolve the real context window for a model.

    Precedence: an exact-match configured override, then a positive integer
    provider-reported ``context_length``, then unknown (``None``, ``None``).
    LiteLLM candidates are never consulted here; they belong to the separate
    input-limit resolver.
    """
    override = configured_overrides.get(wire_model_id)
    if override is not None:
        return override, ContextWindowSource.CONFIGURED
    provider_value = _resolve_positive_int(provider_context_length)
    if provider_value is not None:
        return provider_value, ContextWindowSource.PROVIDER_REPORTED
    return None, None


def resolve_input_limit_tokens(
    *,
    litellm_catalog_max_input_tokens: object,
) -> tuple[TokenCount | None, InputLimitSource | None]:
    """Resolve the input-limit ceiling for a model.

    Input limit is distinct from the real context window resolved by
    ``resolve_context_window_tokens``: it is a fallback ceiling on prompt
    size, sourced only from the LiteLLM catalog. Callers must not let this
    value overwrite a resolved ``context_window_tokens``.
    """
    catalog_value = _resolve_positive_int(litellm_catalog_max_input_tokens)
    if catalog_value is not None:
        return catalog_value, InputLimitSource.LITELLM_CATALOG
    return None, None

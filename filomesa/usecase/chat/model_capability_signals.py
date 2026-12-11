"""Extraction of provider-neutral capability signals from raw provider model payloads.

This module owns the boundary between provider-specific upstream extension
fields (for example llama-swap's ``architecture``/``capabilities`` blocks, see
``config/schema/llama-swap-models.gen.json`` for the field-name source of
truth) and the domain's ``ProviderCapabilitySignals`` contract. It also owns
the shared two-stage capability resolution (provider-direct signals first,
LiteLLM catalog fallback second) that ``/v1/models`` and the model catalog
both consume, so the domain resolver in ``model_metadata.py`` never sees
provider-specific dict keys or LiteLLM key shapes.
"""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    StrictStr,
    TypeAdapter,
    ValidationError,
)

from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.domain.value_objects.identifiers import ByteSize, ProviderModelId
from filomesa.domain.value_objects.model_metadata import (
    ModelCapabilityResolution,
    ProviderCapabilitySignals,
    resolve_model_capability_resolution,
)
from filomesa.domain.value_objects.provider_model import ProviderModel

_RAW_METADATA_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


class _RawArchitectureExtension(BaseModel):
    """Raw shape of llama-swap's `architecture` upstream extension field.

    Fields absent from the payload stay `None` (undeclared); a `None` value
    is also treated as undeclared rather than as an error, since providers
    that omit or null out a field carry no capability judgment either way.
    Modality lists use `StrictStr` so non-string entries fail validation
    instead of being coerced, and the whole (malformed) field is then
    treated as undeclared rather than partially trusted.
    """

    model_config = ConfigDict(extra="ignore")

    input_modalities: list[StrictStr] | None = None
    output_modalities: list[StrictStr] | None = None


class _RawLlamaSwapFamily(BaseModel):
    """Validate llama-swap's optional model family metadata without coercion."""

    model_config = ConfigDict(extra="forbid")

    value: StrictStr = Field(min_length=1)


class _RawLlamaSwapByteSize(BaseModel):
    """Validate a llama-swap byte-valued field as a finite positive JSON number."""

    model_config = ConfigDict(extra="forbid")

    value: StrictInt | StrictFloat = Field(gt=0, allow_inf_nan=False)


class ProviderModelAttributes(BaseModel):
    """Provider-neutral model attributes normalized from upstream metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_family: str | None = None
    estimated_vram_bytes: ByteSize | None = None
    file_size_bytes: ByteSize | None = None


def extract_provider_capability_signals(model: ProviderModel) -> ProviderCapabilitySignals:
    """Normalize a provider model's raw ``architecture``/``capabilities`` extensions.

    The architecture extension is the single provider-direct source for all
    four directions. A missing or malformed extension is left invalid so the
    caller may use the LiteLLM catalog as a whole-source fallback.
    """
    architecture = _validate(_RawArchitectureExtension, getattr(model, "architecture", None))
    llama_swap = extract_llama_swap_metadata(model)
    reasoning_supported = llama_swap.get("reasoning_supported") if llama_swap is not None else None
    return ProviderCapabilitySignals(
        provider_metadata_valid=architecture is not None,
        input_modalities=frozenset(architecture.input_modalities or []) if architecture else frozenset(),
        output_modalities=frozenset(architecture.output_modalities or []) if architecture else frozenset(),
        reasoning_supported=reasoning_supported if type(reasoning_supported) is bool else None,
        embeddings_supported=_declared_embeddings(getattr(model, "capabilities", None)),
    )


def _declared_embeddings(raw_capabilities: object) -> bool | None:
    """Read llama-swap's literal boolean ``capabilities.embeddings``; anything else is undeclared."""
    try:
        capabilities = _RAW_METADATA_ADAPTER.validate_python(raw_capabilities)
    except ValidationError:
        return None
    declared = capabilities.get("embeddings")
    return declared if type(declared) is bool else None


def extract_llama_swap_metadata(model: ProviderModel) -> dict[str, object] | None:
    """Validate and return the raw `meta.llamaswap` dict, or `None` if absent/malformed.

    Shared by capability, attribute, and composer chat-parameter normalization in
    ``filomesa.usecase.chat`` so all consumers of llama-swap's `meta.llamaswap`
    extension agree on the same missing/malformed-metadata boundary.
    """
    try:
        meta = _RAW_METADATA_ADAPTER.validate_python(getattr(model, "meta", None))
    except ValidationError:
        return None
    llamaswap = meta.get("llamaswap")
    if not isinstance(llamaswap, dict):
        return None
    return _RAW_METADATA_ADAPTER.validate_python(llamaswap)


def extract_provider_model_attributes(model: ProviderModel) -> ProviderModelAttributes:
    """Normalize explicit llama-swap model metadata to provider-neutral attributes.

    Only ``meta.llamaswap.model_family``, ``meta.llamaswap.estimated_vram_bytes``,
    and ``meta.llamaswap.file_size_bytes`` are part of this contract. Other
    llama-swap metadata is intentionally ignored, and each malformed value
    independently normalizes to unknown.
    """
    llamaswap = extract_llama_swap_metadata(model)
    if llamaswap is None:
        return ProviderModelAttributes()

    family = _validated_family(llamaswap.get("model_family"))
    if isinstance(family, str) and not family.strip():
        family = None
    return ProviderModelAttributes(
        model_family=family,
        estimated_vram_bytes=_validated_byte_size(llamaswap.get("estimated_vram_bytes")),
        file_size_bytes=_validated_byte_size(llamaswap.get("file_size_bytes")),
    )


def _validate[T: BaseModel](model_type: type[T], raw: object) -> T | None:
    if not isinstance(raw, dict):
        return None
    try:
        return model_type.model_validate(raw)
    except ValidationError:
        return None


def _validated_family(raw: object) -> str | None:
    if raw is None:
        return None
    try:
        return _RawLlamaSwapFamily.model_validate({"value": raw}).value
    except ValidationError:
        return None


def _validated_byte_size(raw: object) -> ByteSize | None:
    """Validate and round a llama-swap byte-valued field, or normalize to unknown."""
    if raw is None:
        return None
    try:
        size = _RawLlamaSwapByteSize.model_validate({"value": raw}).value
    except ValidationError:
        return None
    return round(size)


async def resolve_model_capability_resolution_for_model(
    model: ProviderModel,
    *,
    provider_local_id: ProviderModelId,
    catalog_eligible: bool,
    litellm_catalog: LiteLLMContextCatalogLookup | None,
) -> ModelCapabilityResolution:
    """Resolve one model while preserving the selected source provenance."""
    stored = getattr(model, "capability_resolution", None)
    if isinstance(stored, ModelCapabilityResolution):
        resolution = stored
    else:
        resolution = resolve_model_capability_resolution(provider_signals=extract_provider_capability_signals(model))

    if resolution.provider_metadata_valid or not catalog_eligible or litellm_catalog is None:
        return resolution
    return resolve_model_capability_resolution(
        provider_signals=extract_provider_capability_signals(model),
        litellm_signals=await litellm_catalog.get_capabilities(provider_local_id),
    )


__all__ = [
    "ProviderModelAttributes",
    "extract_llama_swap_metadata",
    "extract_provider_capability_signals",
    "extract_provider_model_attributes",
    "resolve_model_capability_resolution_for_model",
]

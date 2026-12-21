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
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort

_RAW_METADATA_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])
_RAW_REASONING_EFFORTS_ADAPTER: TypeAdapter[list[StrictStr]] = TypeAdapter(list[StrictStr])
_RAW_OBJECT_LIST_ADAPTER: TypeAdapter[list[object]] = TypeAdapter(list[object])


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


class _RawReasoningBlock(BaseModel):
    """OpenRouter-compatible reasoning declaration in `/v1/models`."""

    model_config = ConfigDict(extra="ignore")

    supported_efforts: list[StrictStr] | None = None


class _RawReasoningOption(BaseModel):
    """Vercel-compatible effort option in `/v1/models`."""

    model_config = ConfigDict(extra="ignore")

    type: StrictStr
    values: list[StrictStr] | None = None


class ProviderModelAttributes(BaseModel):
    """Provider-neutral model attributes normalized from upstream metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    model_family: str | None = None
    estimated_vram_bytes: ByteSize | None = None
    file_size_bytes: ByteSize | None = None


def extract_provider_capability_signals(model: ProviderModel) -> ProviderCapabilitySignals:
    """Normalize a provider model's raw capability and reasoning extensions.

    The architecture extension is the single provider-direct source for all
    four directions. A missing or malformed extension is left invalid so the
    caller may use the LiteLLM catalog as a whole-source fallback.
    """
    architecture = _validate(_RawArchitectureExtension, getattr(model, "architecture", None))
    llama_swap = extract_llama_swap_metadata(model)
    reasoning_supported, reasoning_efforts = _reasoning_declaration(model, llama_swap)
    return ProviderCapabilitySignals(
        provider_metadata_valid=architecture is not None,
        input_modalities=frozenset(architecture.input_modalities or []) if architecture else frozenset(),
        output_modalities=frozenset(architecture.output_modalities or []) if architecture else frozenset(),
        reasoning_supported=reasoning_supported if type(reasoning_supported) is bool else None,
        reasoning_efforts=reasoning_efforts,
        embeddings_supported=_declared_embeddings(getattr(model, "capabilities", None)),
    )


def _reasoning_declaration(
    model: ProviderModel, llama_swap: dict[str, object] | None
) -> tuple[bool | None, tuple[ReasoningEffort, ...] | None]:
    """Normalize llama-swap's canonical metadata and standard model-list shapes."""
    metadata_supported, metadata_efforts, efforts_declared = _llama_swap_reasoning_declaration(llama_swap)
    if metadata_supported is False:
        return False, None
    if efforts_declared:
        return True if metadata_supported is None else metadata_supported, metadata_efforts
    has_standard_reasoning, standard_efforts = _standard_reasoning_declaration(model)
    if standard_efforts is not None:
        return True if metadata_supported is None else metadata_supported, standard_efforts
    if has_standard_reasoning:
        return True if metadata_supported is None else metadata_supported, None
    return metadata_supported, None


def _llama_swap_reasoning_declaration(
    llama_swap: dict[str, object] | None,
) -> tuple[bool | None, tuple[ReasoningEffort, ...] | None, bool]:
    """Read canonical llama-swap reasoning fields and the legacy support flag."""
    if llama_swap is None:
        return None, None, False
    metadata_supported: bool | None = None
    metadata_efforts: tuple[ReasoningEffort, ...] | None = None
    efforts_declared = False
    raw_reasoning = llama_swap.get("reasoning")
    if isinstance(raw_reasoning, dict):
        try:
            reasoning = _RAW_METADATA_ADAPTER.validate_python(raw_reasoning)
        except ValidationError:  # pragma: no cover - JSON object keys are strings
            reasoning = {}
        raw_supported = reasoning.get("supported")
        metadata_supported = raw_supported if type(raw_supported) is bool else None
        try:
            raw_efforts = _RAW_REASONING_EFFORTS_ADAPTER.validate_python(reasoning.get("efforts"))
        except ValidationError:
            raw_efforts = None
        if raw_efforts is not None:
            efforts_declared = True
            metadata_efforts = _normalize_reasoning_efforts(raw_efforts)
    legacy_supported = llama_swap.get("reasoning_supported")
    if metadata_supported is None and type(legacy_supported) is bool:
        metadata_supported = legacy_supported
    return metadata_supported, metadata_efforts, efforts_declared


def _standard_reasoning_declaration(model: ProviderModel) -> tuple[bool, tuple[ReasoningEffort, ...] | None]:
    """Read standard reasoning blocks and effort options from `/v1/models`."""
    reasoning = _validate(_RawReasoningBlock, getattr(model, "reasoning", None))
    efforts = _normalize_reasoning_efforts(reasoning.supported_efforts if reasoning else None)
    if efforts is not None:
        return True, efforts
    try:
        raw_options = _RAW_OBJECT_LIST_ADAPTER.validate_python(getattr(model, "reasoning_options", None))
    except ValidationError:
        return reasoning is not None, None
    found_effort_option = False
    for raw_option in raw_options:
        option = _validate(_RawReasoningOption, raw_option)
        if option is not None and option.type == "effort":
            found_effort_option = True
            efforts = _normalize_reasoning_efforts(option.values)
            if efforts is not None:
                return True, efforts
    return reasoning is not None or found_effort_option, None


def _normalize_reasoning_efforts(raw_efforts: list[str] | None) -> tuple[ReasoningEffort, ...] | None:
    """Return known values, preserving a declared empty list and dropping unknown names."""
    if raw_efforts is None:
        return None
    if not raw_efforts:
        return ()
    normalized: list[ReasoningEffort] = []
    for value in raw_efforts:
        try:
            effort = ReasoningEffort(value)
        except ValueError:
            continue
        if effort not in normalized:
            normalized.append(effort)
    return tuple(normalized) or None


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

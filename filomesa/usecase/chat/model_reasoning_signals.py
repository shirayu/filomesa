"""Reasoning support and effort declarations from raw provider model payloads."""

from pydantic import BaseModel, ConfigDict, StrictStr, TypeAdapter, ValidationError

from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort

_RAW_METADATA_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])
_RAW_REASONING_EFFORTS_ADAPTER: TypeAdapter[list[StrictStr]] = TypeAdapter(list[StrictStr])
_RAW_OBJECT_LIST_ADAPTER: TypeAdapter[list[object]] = TypeAdapter(list[object])


class _RawReasoningBlock(BaseModel):
    """OpenRouter-compatible reasoning declaration in `/v1/models`."""

    model_config = ConfigDict(extra="ignore")

    supported_efforts: list[StrictStr] | None = None
    # Untyped so a malformed flag cannot invalidate the effort list beside it.
    mandatory: object = None


class _RawReasoningOption(BaseModel):
    """Vercel-compatible effort option in `/v1/models`."""

    model_config = ConfigDict(extra="ignore")

    type: StrictStr
    values: list[StrictStr] | None = None


def resolve_reasoning_declaration(
    model: ProviderModel, llama_swap: dict[str, object] | None
) -> tuple[bool | None, tuple[ReasoningEffort, ...] | None]:
    """Return declared reasoning support and the effort levels to offer."""
    supported, efforts = _declared_reasoning(model, llama_swap)
    if efforts and not _reasoning_is_mandatory(model, llama_swap):
        efforts = _with_none_effort(efforts)
    return supported, efforts


def validate_optional_block[T: BaseModel](model_type: type[T], raw: object) -> T | None:
    """Validate an optional upstream object block, or treat it as undeclared."""
    if not isinstance(raw, dict):
        return None
    try:
        return model_type.model_validate(raw)
    except ValidationError:
        return None


def _declared_reasoning(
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


def _reasoning_is_mandatory(model: ProviderModel, llama_swap: dict[str, object] | None) -> bool:
    """Return whether either declaration says reasoning cannot be turned off."""
    blocks = (getattr(model, "reasoning", None), (llama_swap or {}).get("reasoning"))
    declarations = (validate_optional_block(_RawReasoningBlock, block) for block in blocks)
    return any(declaration is not None and declaration.mandatory is True for declaration in declarations)


def _with_none_effort(efforts: tuple[ReasoningEffort, ...]) -> tuple[ReasoningEffort, ...]:
    """Offer `none` even when the upstream list omits it.

    Effort lists can name only thinking levels: llama.cpp leaves `none` out of its
    template levels although it accepts the value to disable reasoning.
    """
    if ReasoningEffort.NONE in efforts:
        return efforts
    return (ReasoningEffort.NONE, *efforts)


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
    reasoning = validate_optional_block(_RawReasoningBlock, getattr(model, "reasoning", None))
    efforts = _normalize_reasoning_efforts(reasoning.supported_efforts if reasoning else None)
    if efforts is not None:
        return True, efforts
    try:
        raw_options = _RAW_OBJECT_LIST_ADAPTER.validate_python(getattr(model, "reasoning_options", None))
    except ValidationError:
        return reasoning is not None, None
    found_effort_option = False
    for raw_option in raw_options:
        option = validate_optional_block(_RawReasoningOption, raw_option)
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

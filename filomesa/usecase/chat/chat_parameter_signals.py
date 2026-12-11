"""Normalization of raw llama-swap composer generation parameter metadata.

This module owns the adapter boundary between llama-swap's `meta.llamaswap.recommended_<parameter>`
scalar keys and the domain's `RecommendedChatParams` contract. It is the single source both
`ModelResponse` conversion and catalog `ProviderAppearance` construction consume, so their
recommendations cannot diverge.

llama-swap's `/v1/models` `supported_parameters` field only ever reports `tools`/`tool_choice`
support (see llama-swap's `renderCapabilities`); it carries no signal about the composer's
generation-parameter vocabulary (temperature, top_p, etc.), so this module does not derive a
supported-parameters gate from it.
"""

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    ValidationError,
)

from filomesa.domain.value_objects.chat_params import RecommendedChatParams
from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.usecase.chat.model_capability_signals import extract_llama_swap_metadata


class _RawRecommendedFloat(BaseModel):
    """Validate a recommended float-valued chat parameter without bool/int coercion."""

    model_config = ConfigDict(extra="forbid")

    value: StrictFloat = Field(allow_inf_nan=False)


class _RawRecommendedInt(BaseModel):
    """Validate a recommended int-valued chat parameter without bool coercion."""

    model_config = ConfigDict(extra="forbid")

    value: StrictInt


_RECOMMENDED_FLOAT_RANGE: dict[str, tuple[float, float]] = {
    "temperature": (0.0, 2.0),
    "top_p": (0.0, 1.0),
    "frequency_penalty": (-2.0, 2.0),
    "presence_penalty": (-2.0, 2.0),
}


def extract_chat_parameter_signals(model: ProviderModel) -> RecommendedChatParams | None:
    """Normalize raw llama-swap `meta.llamaswap.recommended_<parameter>` metadata.

    These flat scalar keys are this repository's own config extension (not part of the
    upstream schema). Each key is validated independently against the same type/range as
    the corresponding `ChatParams` field; an invalid value drops only that field rather
    than the whole model.
    """
    llamaswap = extract_llama_swap_metadata(model)
    if llamaswap is None:
        return None

    float_fields: dict[str, float] = {}
    for key, (low, high) in _RECOMMENDED_FLOAT_RANGE.items():
        value = _validated_recommended_float(llamaswap.get(f"recommended_{key}"), low, high)
        if value is not None:
            float_fields[key] = value
    max_completion_tokens = _validated_recommended_int(llamaswap.get("recommended_max_completion_tokens"), ge=1)
    seed = _validated_recommended_int(llamaswap.get("recommended_seed"), ge=None)

    if not float_fields and max_completion_tokens is None and seed is None:
        return None
    return RecommendedChatParams(
        max_completion_tokens=max_completion_tokens,
        seed=seed,
        **float_fields,
    )


def _validated_recommended_float(raw: object, low: float, high: float) -> float | None:
    if raw is None:
        return None
    try:
        value = _RawRecommendedFloat.model_validate({"value": raw}).value
    except ValidationError:
        return None
    if not (low <= value <= high):
        return None
    return value


def _validated_recommended_int(raw: object, *, ge: int | None) -> int | None:
    if raw is None:
        return None
    try:
        value = _RawRecommendedInt.model_validate({"value": raw}).value
    except ValidationError:
        return None
    if ge is not None and value < ge:
        return None
    return value


__all__ = ["extract_chat_parameter_signals"]

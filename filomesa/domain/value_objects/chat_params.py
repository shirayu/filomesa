"""Chat parameters value object."""

from enum import StrEnum

from openai.types.chat import (
    ChatCompletionAudioParam,
    ChatCompletionPredictionContentParam,
    ChatCompletionStreamOptionsParam,
    ChatCompletionToolChoiceOptionParam,
    ChatCompletionToolUnionParam,
    completion_create_params,
)
from openai.types.shared_params.metadata import Metadata
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator

from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort


class ChatModality(StrEnum):
    """Allowed chat modalities."""

    TEXT = "text"
    AUDIO = "audio"


class ChatServiceTier(StrEnum):
    """Allowed chat service tiers."""

    AUTO = "auto"
    DEFAULT = "default"
    FLEX = "flex"
    SCALE = "scale"
    PRIORITY = "priority"


class ChatVerbosity(StrEnum):
    """Allowed chat verbosity levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class ChatParameterKey(StrEnum):
    """Closed vocabulary of composer-exposed generation parameters.

    This is the single public contract shared by ``RecommendedChatParams`` and any future
    composer consumer. Values not in this vocabulary are intentionally outside the
    composer-facing generation parameter surface; provider-only and session-scoped fields remain
    separate.
    """

    TEMPERATURE = "temperature"
    TOP_P = "top_p"
    FREQUENCY_PENALTY = "frequency_penalty"
    PRESENCE_PENALTY = "presence_penalty"
    MAX_COMPLETION_TOKENS = "max_completion_tokens"
    SEED = "seed"


class RecommendedChatParams(BaseModel):
    """Model-recommended default values for the composer-exposed parameter vocabulary.

    Mirrors ``ChatParams``' type and range for each of the six ``ChatParameterKey`` fields.
    Strict and closed: normalization at the adapter boundary (see
    ``filomesa.usecase.chat.model_capability_signals``) independently validates each field and
    drops invalid ones rather than failing the whole model.
    """

    model_config = ConfigDict(extra="forbid")

    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    max_completion_tokens: int | None = Field(default=None, ge=1)
    seed: int | None = None


STRUCTURED_RESPONSE_FORMAT_TYPES = frozenset({"json_object", "json_schema"})


class JsonSchemaType(StrEnum):
    """JSON Schema primitive type vocabulary accepted by provider schemas."""

    ARRAY = "array"
    BOOLEAN = "boolean"
    INTEGER = "integer"
    NULL = "null"
    NUMBER = "number"
    OBJECT = "object"
    STRING = "string"


_JSON_SCHEMA_OBJECT_ADAPTER = TypeAdapter(dict[str, object])
_JSON_SCHEMA_ALTERNATIVES_ADAPTER = TypeAdapter(list[object])


def _validate_json_schema(schema: object, path: str = "schema") -> str | None:
    """Return the first common structural error without claiming full meta-schema validation."""
    pending = [(schema, path)]
    while pending:
        current_schema, current_path = pending.pop()
        error = _validate_json_schema_node(current_schema, current_path, pending)
        if error is not None:
            return error
    return None


def _validate_json_schema_node(
    schema: object,
    path: str,
    pending: list[tuple[object, str]],
) -> str | None:
    if isinstance(schema, bool):
        return None
    if not isinstance(schema, dict):
        return f"{path} must be an object"
    schema_object = _JSON_SCHEMA_OBJECT_ADAPTER.validate_python(schema)

    error = _validate_json_schema_type(schema_object.get("type"), path)
    if error is not None:
        return error
    return _enqueue_json_schema_children(schema_object, path, pending)


def _validate_json_schema_type(schema_type: object, path: str) -> str | None:
    if schema_type is None:
        return None
    types = (
        _JSON_SCHEMA_ALTERNATIVES_ADAPTER.validate_python(schema_type)
        if isinstance(schema_type, list)
        else [schema_type]
    )
    schema_type_values = {kind.value for kind in JsonSchemaType}
    if not types or any(not isinstance(item, str) or item not in schema_type_values for item in types):
        return f"{path}.type must use JSON Schema type values"
    return None


def _enqueue_json_schema_children(
    schema: dict[str, object],
    path: str,
    pending: list[tuple[object, str]],
) -> str | None:
    properties = schema.get("properties")
    if properties is not None:
        if not isinstance(properties, dict):
            return f"{path}.properties must be an object"
        for name, child in _JSON_SCHEMA_OBJECT_ADAPTER.validate_python(properties).items():
            pending.append((child, f"{path}.properties.{name}"))

    if "items" in schema:
        pending.append((schema["items"], f"{path}.items"))

    if "anyOf" in schema:
        alternatives = schema["anyOf"]
        if not isinstance(alternatives, list) or not alternatives:
            return f"{path}.anyOf must be a non-empty array"
        alternatives = _JSON_SCHEMA_ALTERNATIVES_ADAPTER.validate_python(alternatives)
        for index, child in enumerate(alternatives):
            pending.append((child, f"{path}.anyOf[{index}]"))
    return None


class ChatParams(BaseModel):
    """Type-safe chat completion parameter configuration."""

    model_config = ConfigDict(arbitrary_types_allowed=True, extra="allow", use_enum_values=True)

    audio: ChatCompletionAudioParam | None = None
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    function_call: completion_create_params.FunctionCall | None = None
    functions: list[completion_create_params.Function] | None = None
    logit_bias: dict[str, float] | None = None
    logprobs: bool | None = None
    max_completion_tokens: int | None = Field(default=None, ge=1)
    max_tokens: int | None = Field(default=None, ge=1)
    metadata: Metadata | None = None
    modalities: list[ChatModality] | None = None
    n: int | None = Field(default=None, ge=1)
    parallel_tool_calls: bool | None = None
    prediction: ChatCompletionPredictionContentParam | None = None
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0)
    prompt_cache_key: str | None = None
    reasoning_effort: ReasoningEffort | None = None
    response_format: completion_create_params.ResponseFormat | None = None
    safety_identifier: str | None = None
    seed: int | None = None
    service_tier: ChatServiceTier | None = None
    stop: str | list[str] | None = None
    store: bool | None = None
    stream_options: ChatCompletionStreamOptionsParam | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=2.0)
    tool_choice: ChatCompletionToolChoiceOptionParam | None = None
    tools: list[ChatCompletionToolUnionParam] | None = None
    top_k: int | None = Field(default=None, ge=0)
    repetition_penalty: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    top_logprobs: int | None = Field(default=None, ge=1, le=20)
    top_p: float | None = Field(default=None, ge=0.0, le=1.0)
    user: str | None = None
    verbosity: ChatVerbosity | None = None
    web_search_options: completion_create_params.WebSearchOptions | None = None

    @field_validator("response_format")
    @classmethod
    def validate_response_format(
        cls, value: completion_create_params.ResponseFormat | None
    ) -> completion_create_params.ResponseFormat | None:
        """Reject ``json_schema`` without a schema instead of silently generating unconstrained output."""
        if value is not None and value["type"] == "json_schema":
            json_schema = value["json_schema"]
            if "schema" not in json_schema:
                raise ValueError("response_format json_schema requires a schema")
            schema_error = _validate_json_schema(json_schema.get("schema"))
            if schema_error is not None:
                raise ValueError(schema_error)
        return value

    @property
    def has_structured_output(self) -> bool:
        """Whether ``response_format`` constrains output to JSON (``json_object`` or ``json_schema``)."""
        return self.response_format is not None and self.response_format["type"] in STRUCTURED_RESPONSE_FORMAT_TYPES


def apply_reasoning_capability_gate(params: ChatParams, capabilities: ModelCapabilities) -> ChatParams:
    """Remove reasoning effort unless the selected model explicitly supports it."""
    if capabilities.reasoning == CapabilitySupport.SUPPORTED:
        return params
    return params.model_copy(update={"reasoning_effort": None})

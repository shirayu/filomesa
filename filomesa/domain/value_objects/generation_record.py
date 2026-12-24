"""Generation record value objects.

Generation data is represented by three role-specific value objects:

- ``GenerationRequestSnapshot`` — what was generated and with which settings.
- ``GenerationResult`` — the result summary (finish reason, token usage, failure diagnosis).
- ``GenerationTelemetry`` — observed generation-process values.

``GenerationRecord`` is a read-only composition helper for app/UI layers only.
The canonical storage shape is the three separate fields on ``ChatMessage``.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    WrapSerializer,
    model_validator,
)

from filomesa.domain.errors.codes import ErrorCode
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_prompt_config import ChatPromptConfig, HistoryMessageSelection
from filomesa.domain.value_objects.identifiers import DurationMilliseconds, ErrorId, MessageId, PartId, TokenCount
from filomesa.domain.value_objects.json_types import JsonValue
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions


class GenerationContextSelection(BaseModel):
    """Selection provenance for history messages included in a generation request."""

    message_ids: list[MessageId]
    selected_message_count: int | None = Field(
        default=None,
        ge=0,
        description="Number of backend-selected saved history messages included in the provider request.",
    )

    @model_validator(mode="after")
    def validate_message_ids(self) -> Self:
        if len(self.message_ids) != len(set(self.message_ids)):
            raise ValueError("context selection message_ids must not contain duplicates")
        if self.selected_message_count is not None and self.selected_message_count < len(self.message_ids):
            raise ValueError("selected_message_count must include every saved context selection message ID")
        return self


class GenerationRequestSnapshot(BaseModel):
    """Snapshot of what was generated and with which settings."""

    model: str | None = None
    chat_params: ChatParams | None = None
    chat_prompt_config: ChatPromptConfig | None = None
    provider_request_options: ProviderRequestOptions | None = None
    context_selection: GenerationContextSelection | None = None
    prompt_length: int | None = None
    prefix_length: int | None = None

    def to_record(self) -> dict[str, object]:
        """Return the recorded form: what storage keeps and API outputs carry, without unset keys."""
        return self.model_dump(mode="json", exclude_none=True)

    def with_context_provenance(
        self,
        *,
        chat_prompt_config: ChatPromptConfig | None = None,
        context_selection: GenerationContextSelection | None = None,
    ) -> Self:
        """Return a snapshot with request context merged and all domain invariants revalidated."""
        values = self.model_dump(mode="python")
        if chat_prompt_config is not None:
            values["chat_prompt_config"] = chat_prompt_config
        if context_selection is not None:
            values["context_selection"] = context_selection
        return type(self).model_validate(values)

    @model_validator(mode="after")
    def validate_context_selection_against_history_setting(self) -> Self:
        selection = self.context_selection
        if selection is None:
            return self

        if (
            self.chat_prompt_config is not None
            and self.chat_prompt_config.history_message_selection
            == HistoryMessageSelection.COMPLETED_USER_ASSISTANT_PAIRS
        ):
            return self

        history_message_count = self.chat_prompt_config.history_message_count if self.chat_prompt_config else None
        if history_message_count == 0 and (selection.message_ids or selection.selected_message_count != 0):
            raise ValueError("zero history_message_count must select zero history messages")
        if history_message_count is not None and history_message_count > 0:
            selected_count = selection.selected_message_count
            if selected_count is not None and selected_count > history_message_count:
                raise ValueError("selected history count must not exceed history_message_count")
            if len(selection.message_ids) > history_message_count:
                raise ValueError("saved context message IDs must not exceed history_message_count")
        return self


def _serialize_recorded(value: GenerationRequestSnapshot, _handler: SerializerFunctionWrapHandler):
    return value.to_record()


RecordedGenerationRequest = Annotated[GenerationRequestSnapshot, WrapSerializer(_serialize_recorded)]
"""A snapshot in an API output, serialized in its recorded form."""


class TokenUsage(BaseModel):
    """Token accounting for a generation."""

    prompt_tokens: TokenCount | None = None
    completion_tokens: TokenCount | None = None
    total_tokens: TokenCount | None = None


class FinishReason(StrEnum):
    """Closed vocabulary of why a generation ended.

    OpenAI-compatible provider values plus the app-owned ``aborted``. Any other
    value is represented as ``other``; see ``normalize_finish_reason``.
    """

    STOP = "stop"
    LENGTH = "length"
    CONTENT_FILTER = "content_filter"
    TOOL_CALLS = "tool_calls"
    FUNCTION_CALL = "function_call"
    ABORTED = "aborted"
    OTHER = "other"


def normalize_finish_reason(raw: str | None) -> FinishReason | None:
    """Map a raw finish reason (provider input or persisted JSON) to the closed vocabulary.

    Empty input stays ``None``; values outside the vocabulary become ``OTHER``.
    """
    if not raw:
        return None
    try:
        return FinishReason(raw)
    except ValueError:
        return FinishReason.OTHER


class GenerationFailureSource(StrEnum):
    """Who observed a generation failure. Assigned by the server, never chosen by a client."""

    SERVER_OBSERVED = "server_observed"
    CLIENT_REPORTED = "client_reported"


class StreamFailurePhase(StrEnum):
    """Where in the provider stream a failure was observed. Records ordering, not a cause."""

    FIRST_TOKEN = "first-token"
    INTER_CHUNK = "inter-chunk"
    PROVIDER_DISCONNECT = "provider_disconnect"
    PROVIDER_EOF = "provider_eof"
    PROVIDER_LOAD_EOF = "provider_load_eof"


class GenerationFailure(BaseModel):
    """Diagnosis of a generation that ended in an application-visible failure.

    Kept apart from ``FinishReason``, which describes why a provider stopped generating.
    Provider detail text and raw error context are deliberately not part of this contract.
    """

    model_config = ConfigDict(frozen=True)

    source: GenerationFailureSource
    error_id: ErrorId | None = None
    error_code: ErrorCode | None = None
    phase: StreamFailurePhase | None = None


class GenerationResult(BaseModel):
    """Summary of the generation result. Holds no observed timing."""

    finish_reason: FinishReason | None = None
    token_usage: TokenUsage | None = None
    failure: GenerationFailure | None = Field(
        default=None, description="Failure diagnosis; absent when the generation did not fail."
    )

    def with_failure_source(self, source: GenerationFailureSource) -> GenerationResult:
        """Return this result with its failure, if any, attributed to ``source``."""
        if self.failure is None or self.failure.source == source:
            return self
        return self.model_copy(update={"failure": self.failure.model_copy(update={"source": source})})


class PartTelemetry(BaseModel):
    """Observed values that belong to a specific ContentPart."""

    source: str | None = None
    generated_started_at: datetime | None = None
    generated_completed_at: datetime | None = None
    metadata: dict[str, JsonValue] | None = None


class PartTransitionKind(StrEnum):
    """Kinds of part-to-part / stream-phase transitions."""

    REASONING_TO_ANSWER = "reasoning_to_answer"


class PartTransitionTelemetry(BaseModel):
    """Observed values for a transition between parts or stream phases."""

    from_part_id: PartId | None = None
    to_part_id: PartId | None = None
    kind: PartTransitionKind
    at: datetime | None = None
    duration_ms: DurationMilliseconds | None = None
    metadata: dict[str, JsonValue] | None = None


class GenerationTelemetry(BaseModel):
    """Observed values of the generation process."""

    started_at: datetime | None = None
    completed_at: datetime | None = None
    time_to_first_token_ms: DurationMilliseconds | None = None
    part_telemetry: dict[str, PartTelemetry] | None = None
    transition_telemetry: list[PartTransitionTelemetry] | None = None


class GenerationRecord(BaseModel):
    """Read-only composition of the three generation fields.

    For app / UI composition only. Not a DB storage shape and not a canonical
    field on ``ChatMessage`` — that entity keeps the three fields separately.
    """

    request: GenerationRequestSnapshot | None = None
    result: GenerationResult | None = None
    telemetry: GenerationTelemetry | None = None

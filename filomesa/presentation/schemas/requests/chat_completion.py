"""Chat completion request schema."""

from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    TypeAdapter,
    WithJsonSchema,
    field_validator,
    model_validator,
)

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions

_REQUEST_PAYLOAD_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])
_DISCRIMINATOR_PAYLOAD: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


class WireContentPartType(StrEnum):
    """Closed wire vocabulary for chat-completion content parts."""

    TEXT = "text"
    IMAGE_URL = "image_url"
    INPUT_AUDIO = "input_audio"


WireTextTypeField = Annotated[
    WireContentPartType,
    WithJsonSchema({"type": "string", "const": WireContentPartType.TEXT.value}),
]
WireImageUrlTypeField = Annotated[
    WireContentPartType,
    WithJsonSchema({"type": "string", "const": WireContentPartType.IMAGE_URL.value}),
]
WireInputAudioTypeField = Annotated[
    WireContentPartType,
    WithJsonSchema({"type": "string", "const": WireContentPartType.INPUT_AUDIO.value}),
]


def _ensure_wire_part_type(value: WireContentPartType, expected: WireContentPartType) -> WireContentPartType:
    if value != expected:
        raise AppException(ValidationErrorCode.FIELD_INVALID, f"part type must be {expected.value}")
    return value


class WireImageUrl(BaseModel):
    """Accepted wire shape for an `image_url` content part."""

    model_config = ConfigDict(extra="forbid")

    url: str = Field(min_length=1, description="Media asset reference, historically carried in the url field.")


class WireInputAudio(BaseModel):
    """Accepted wire shape for an `input_audio` content part."""

    model_config = ConfigDict(extra="forbid")

    data: str = Field(min_length=1, description="Media asset reference, historically carried in the data field.")
    format: str = Field(min_length=1, description="Provider-facing audio format identifier.")


class WireTextContentPart(BaseModel):
    """Closed wire content part: plain text."""

    model_config = ConfigDict(extra="forbid")

    type: WireTextTypeField = Field(...)
    text: str = Field(description="Text content. May be empty when combined with other parts.")

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: WireContentPartType) -> WireContentPartType:
        return _ensure_wire_part_type(value, WireContentPartType.TEXT)


class WireImageUrlContentPart(BaseModel):
    """Closed wire content part: image reference."""

    model_config = ConfigDict(extra="forbid")

    type: WireImageUrlTypeField = Field(...)
    image_url: WireImageUrl

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: WireContentPartType) -> WireContentPartType:
        return _ensure_wire_part_type(value, WireContentPartType.IMAGE_URL)


class WireInputAudioContentPart(BaseModel):
    """Closed wire content part: input audio reference."""

    model_config = ConfigDict(extra="forbid")

    type: WireInputAudioTypeField = Field(...)
    input_audio: WireInputAudio

    @field_validator("type")
    @classmethod
    def _validate_type(cls, value: WireContentPartType) -> WireContentPartType:
        return _ensure_wire_part_type(value, WireContentPartType.INPUT_AUDIO)


def _wire_content_part_discriminator(v: object) -> str | None:
    if isinstance(v, dict):
        raw = _DISCRIMINATOR_PAYLOAD.validate_python(v).get("type")
        return str(raw) if isinstance(raw, str) else None
    return str(getattr(v, "type", None) or None) or None


WireContentPart = Annotated[
    Annotated[WireTextContentPart, Tag(WireContentPartType.TEXT)]
    | Annotated[WireImageUrlContentPart, Tag(WireContentPartType.IMAGE_URL)]
    | Annotated[WireInputAudioContentPart, Tag(WireContentPartType.INPUT_AUDIO)],
    Discriminator(_wire_content_part_discriminator),
]


class ChatCompletionRequestMessage(BaseModel):
    """Typed OpenAI-compatible chat completion message.

    `content` accepts the historical plain-string shape or a non-empty list of
    closed wire content parts. The message as a whole must carry at least one
    non-empty text part, an image part, or an audio part. Unknown or malformed
    content part shapes are rejected instead of silently dropped.
    """

    model_config = ConfigDict(extra="forbid")

    role: MessageRole
    content: str | list[WireContentPart] = Field(min_length=1)
    name: str | None = None

    @model_validator(mode="after")
    def validate_message_has_meaningful_content(self) -> ChatCompletionRequestMessage:
        if isinstance(self.content, str):
            if self.content.strip():
                return self
            raise ValueError("Message content must be non-empty; empty-text-only content is rejected")
        for part in self.content:
            if isinstance(part, WireTextContentPart) and part.text.strip():
                return self
            if isinstance(part, WireImageUrlContentPart | WireInputAudioContentPart):
                return self
        raise ValueError(
            "Message content must include non-empty text, an image, or audio; empty-text-only content is rejected"
        )


class ChatCompletionRequest(BaseModel):
    """OpenAI-compatible chat completion request."""

    model_config = ConfigDict(extra="allow")

    model: WireModelId = Field(description="Model identifier, optionally prefixed by provider.")
    messages: list[ChatCompletionRequestMessage] = Field(description="Chat messages payload.")
    provider_request_options: ProviderRequestOptions | None = Field(
        default=None,
        description="Request-scoped options for supported provider adapters.",
    )

    @model_validator(mode="before")
    @classmethod
    def reject_removed_provider_field(cls, data: object) -> dict[str, Any]:
        """Reject the removed provider override while preserving other extensions."""
        if not isinstance(data, dict):
            return {}
        if "provider" in data:
            raise ValueError("The provider field is not supported; qualify model instead")
        return _REQUEST_PAYLOAD_ADAPTER.validate_python(data)

"""Chat request value objects for type safety."""

from __future__ import annotations

from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort

_RAW_DICT_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])
_RAW_LIST_ADAPTER: TypeAdapter[list[Any]] = TypeAdapter(list[Any])


class ProviderRequestMessage(BaseModel):
    """Wire-shaped message parsed from a completion request. Not persisted to DB.

    Media items are parsed into persisted asset references only so the use case can resolve them;
    the provider receives ``ProviderMessage`` values instead.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    role: MessageRole
    # lint: primitive-type-exempt - provider payload text, not the search-index SearchIndexText value
    text_content: str = ""
    raw_content: str | list[dict[str, Any]] | None = Field(default=None, repr=False, exclude=True)
    name: str | None = None

    @model_validator(mode="before")
    @classmethod
    def populate_text_content(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        raw_data = _RAW_DICT_ADAPTER.validate_python(data)

        # Resolve content/text_content aliases and pop "content" to avoid extra field error
        content = raw_data.pop("content", None)
        if content is None:
            content = raw_data.get("text_content")

        if content is not None:
            raw_data["raw_content"] = content
            raw_data["text_content"] = cls._extract_text(content)

        return raw_data

    @classmethod
    def _extract_text(cls, content: Any) -> str:
        """Extract plain text from multimodal content payload."""
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            texts: list[str] = []
            for item in _RAW_LIST_ADAPTER.validate_python(content):
                if isinstance(item, dict):
                    raw_item = _RAW_DICT_ADAPTER.validate_python(item)
                    val = raw_item.get("text") if raw_item.get("type") == "text" else None
                    if isinstance(val, str):
                        texts.append(val)
            return "\n".join(texts)
        return str(content)

    def to_domain_parts(self) -> list[ContentPart]:
        """Convert content payload to domain ContentPart objects.

        This is defense-in-depth over the presentation-layer typed wire schema,
        which is the accepted-vocabulary owner: malformed or unknown content
        items must never reach this point in production. Any item that still
        fails to parse here is rejected loudly rather than silently dropped.
        """
        from filomesa.domain.value_objects.content_part import ContentPartType, TextPart

        if self.raw_content is None:
            return [TextPart(type=ContentPartType.TEXT, text=self.text_content)]

        if isinstance(self.raw_content, str):
            return [TextPart(type=ContentPartType.TEXT, text=self.raw_content)]

        if not self.raw_content:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "Message content list must not be empty")

        return [self._parse_content_part(item) for item in self.raw_content]

    def _parse_content_part(self, item: dict[str, Any]) -> ContentPart:
        """Parse a single content item dict into a domain ContentPart, or reject it."""
        from filomesa.domain.value_objects.content_part import ContentPartType, TextPart

        item_type = item.get("type")
        if item_type == "text" and isinstance(item.get("text"), str):
            return TextPart(type=ContentPartType.TEXT, text=item["text"])

        if item_type == "image_url" and isinstance(item.get("image_url"), dict):
            return self._parse_image_part(item["image_url"])

        if item_type == "input_audio" and isinstance(item.get("input_audio"), dict):
            return self._parse_input_audio_part(item["input_audio"])

        raise AppException(ValidationErrorCode.FIELD_INVALID, f"Unsupported or malformed content part: {item_type!r}")

    def _parse_image_part(self, image_url_dict: dict[str, Any]) -> Any:
        """Parse image_url dict into a domain ImagePart, or reject malformed input."""
        import uuid

        from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, ImageQualityHint

        url = image_url_dict.get("url")
        if not isinstance(url, str):
            raise AppException(ValidationErrorCode.FIELD_INVALID, "image_url content part is missing a string url")

        try:
            # We expect the historical "url" field to contain the media_asset_id UUID string.
            media_asset_id = uuid.UUID(url)
        except ValueError, TypeError:
            # Fallback to the nil UUID (all-zeros) if parsing fails.
            # This avoids crash in the parsing phase and delegates validation to the subsequent DB/repository
            # layer, where the nil UUID will be safely rejected as "not found" (FIELD_INVALID).
            media_asset_id = uuid.UUID(int=0)

        return ImagePart(
            id=uuid.uuid4(),
            type=ContentPartType.IMAGE,
            media_type="image/jpeg",
            media_asset_id=media_asset_id,
            quality_hint=ImageQualityHint.AUTO,
        )

    def _parse_input_audio_part(self, input_audio_dict: dict[str, Any]) -> Any:
        """Parse input_audio dict into a domain InputAudioPart, or reject malformed input."""
        import uuid

        from filomesa.domain.value_objects.content_part import ContentPartType, InputAudioPart

        data = input_audio_dict.get("data")
        if not isinstance(data, str):
            raise AppException(ValidationErrorCode.FIELD_INVALID, "input_audio content part is missing a string data")

        audio_format = input_audio_dict.get("format")
        if not isinstance(audio_format, str):
            raise AppException(ValidationErrorCode.FIELD_INVALID, "input_audio content part is missing a string format")

        try:
            # We expect the "data" field to contain the media_asset_id UUID string.
            media_asset_id = uuid.UUID(data)
        except ValueError, TypeError:
            # Fallback to the nil UUID (all-zeros) if parsing fails.
            # This avoids crash in the parsing phase and delegates validation to the subsequent DB/repository
            # layer, where the nil UUID will be safely rejected as "not found" (FIELD_INVALID).
            media_asset_id = uuid.UUID(int=0)

        return InputAudioPart(
            id=uuid.uuid4(),
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=media_asset_id,
            media_type="audio/wav",
            format=audio_format,
        )

    def _determine_mime_type(self, url: str) -> str:
        """Determine image MIME type from URL."""
        from filomesa.domain.value_objects.media_constraints import MIME_TO_EXT

        if url.startswith("data:"):
            mime, separator, _payload = url[5:].partition(";base64,")
            if separator and mime and ";" not in mime:
                return mime
            return "image/jpeg"

        _stem, separator, ext = url.rpartition(".")
        if separator and ext and ext.isascii() and ext.isalnum():
            ext = ext.lower()
            inverse_mime = {v: k for k, v in MIME_TO_EXT.items()}
            if ext in inverse_mime:
                return inverse_mime[ext]

        return "image/jpeg"


class StreamOptions(BaseModel):
    """Stream options for including usage in streaming responses."""

    model_config = ConfigDict(extra="forbid")

    include_usage: bool = Field(default=True, description="Include usage information in the final chunk")


class ChatCompletionParameters(BaseModel):
    """Model-independent parameters accepted by the chat completion use case."""

    model_config = ConfigDict(extra="allow")

    messages: Any = Field(default_factory=list)
    stream: bool = False
    stop: Any = None
    temperature: float | None = None
    max_completion_tokens: int | None = None
    max_tokens: int | None = None
    top_p: float | None = None
    top_k: int | None = Field(default=None, ge=0)
    repetition_penalty: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    seed: int | None = None
    reasoning_effort: ReasoningEffort | None = None
    stream_options: Any = None
    provider_options: Any = None
    provider_request_options: ProviderRequestOptions | None = None
    provider_request_options: ProviderRequestOptions | None = None
    chat_prompt_config: Any = None

    @model_validator(mode="before")
    @classmethod
    def reject_removed_provider_field(cls, data: Any) -> Any:
        """Prevent the removed provider override from entering the use case."""
        if isinstance(data, dict) and "provider" in data:
            raise ValueError("The provider field is not supported; qualify model instead")
        return data  # pyright: ignore[reportUnknownVariableType]  # Pydantic validator accepts any dict structure


class ChatCompletionRequest(BaseModel):
    """Type-safe chat completion request."""

    model_config = ConfigDict(extra="allow")  # Allow for metadata fields

    messages: Annotated[list[ProviderMessage], Field(default_factory=list, description="List of chat messages")]
    model: str = Field(description="Model to use for completion")
    model_reference: WireModelId | None = Field(
        default=None,
        description="Client-facing model reference used in generation metadata",
    )
    stream: bool = Field(default=False, description="Whether to stream the response")

    # Provider-neutral tuning options
    temperature: float | None = Field(default=None, ge=0.0, description="Sampling temperature")
    max_tokens: int | None = Field(default=None, gt=0, description="Maximum tokens to generate")
    top_p: float | None = Field(default=None, ge=0.0, le=1.0, description="Nucleus sampling parameter")
    top_k: int | None = Field(default=None, ge=0, description="Top-k sampling parameter; 0 disables top-k sampling")
    repetition_penalty: float | None = Field(default=None, gt=0.0, allow_inf_nan=False)
    frequency_penalty: float | None = Field(default=None, ge=-2.0, le=2.0, description="Frequency penalty")
    presence_penalty: float | None = Field(default=None, ge=-2.0, le=2.0, description="Presence penalty")
    stop: str | list[str] | None = Field(default=None, description="Stop sequences")

    # Additional provider-specific options stay loosely typed
    options: dict[str, Any] = Field(default_factory=dict, description="Provider-specific options")
    provider_request_options: ProviderRequestOptions | None = None

    # Metadata fields for recording request parameters
    chat_params: ChatParams | None = Field(default=None, description="Chat parameters snapshot for metadata recording")

    @model_validator(mode="after")
    def default_model_reference(self) -> ChatCompletionRequest:
        """Use the local model as metadata reference for existing internal callers."""
        if self.model_reference is None:
            self.model_reference = self.model
        return self


class ChatStreamRequest(ChatCompletionRequest):
    """Type-safe chat streaming request."""

    stream_options: StreamOptions | None = Field(default=None, description="Streaming configuration options")

    @model_validator(mode="before")
    @classmethod
    def ensure_stream_enabled(cls, data: dict[str, Any] | object) -> dict[str, Any]:
        """Force stream flag to True for streaming requests."""
        if isinstance(data, dict):
            data["stream"] = True
            return data  # pyright: ignore[reportUnknownVariableType]  # Pydantic validator accepts any dict structure
        return {"stream": True}

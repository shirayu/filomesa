"""Chat request schemas."""

from datetime import datetime
from typing import Annotated, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, TypeAdapter, field_validator, model_validator

from filomesa.domain.constants import ChatTitleValidationSettings, PaginationSettings
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import (
    DecisionInputPart,
    DecisionOutputPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionRevision
from filomesa.domain.value_objects.media_constraints import AUDIO_MAX_PER_MESSAGE, IMAGE_MAX_PER_MESSAGE
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.domain.value_objects.provider_options import ProviderRequestOptions
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.presentation.schemas.requests.chat_part_validation import collect_validated_part

_DISCRIMINATOR_PAYLOAD: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


def _patch_part_type(v: object) -> str:
    if isinstance(v, dict):
        return str(_DISCRIMINATOR_PAYLOAD.validate_python(v).get("type", ""))
    return str(getattr(v, "type", ""))


UserPatchContentPart = Annotated[
    Annotated[TextPart, Tag("text")] | Annotated[TextAttachmentPart, Tag("text_attachment")],
    Discriminator(_patch_part_type),
]

AssistantPatchContentPart = Annotated[
    Annotated[TextPart, Tag("text")]
    | Annotated[TextAttachmentPart, Tag("text_attachment")]
    | Annotated[ReasoningPart, Tag("reasoning")],
    Discriminator(_patch_part_type),
]


class SaveImagePartRequest(ImagePart):
    """Image part accepted at save input: a reference to a stored asset and nothing else."""

    model_config = ConfigDict(extra="forbid")


class SaveInputAudioPartRequest(InputAudioPart):
    """Input audio part accepted at save input: a reference to a stored asset and nothing else."""

    model_config = ConfigDict(extra="forbid")


SaveContentPartRequest = Annotated[
    Annotated[TextPart, Tag("text")]
    | Annotated[TextAttachmentPart, Tag("text_attachment")]
    | Annotated[ReasoningPart, Tag("reasoning")]
    | Annotated[SaveImagePartRequest, Tag("image")]
    | Annotated[SaveInputAudioPartRequest, Tag("input_audio")]
    | Annotated[OutputAudioPart, Tag("output_audio")]
    | Annotated[DecisionInputPart, Tag("decision_input")]
    | Annotated[DecisionOutputPart, Tag("decision_output")],
    Discriminator(_patch_part_type),
]


class _ProviderRequestPatchMessage(BaseModel):
    """Base for role-discriminated provider-only request message patch items.

    Provider request patch messages are never persisted as DB messages. Each role
    owns a closed accepted-part union at the schema level so OpenAPI and generated
    frontend types match runtime validation instead of only narrowing at runtime.
    """

    model_config = ConfigDict(extra="forbid")

    expected_role: ClassVar[MessageRole]
    role: MessageRole = Field(
        description="Provider request role. System prompts belong in chat_prompt_config, not request messages.",
    )

    @model_validator(mode="after")
    def validate_role(self) -> Self:
        if self.role != self.expected_role:
            raise ValueError(f"role must be {self.expected_role.value}")
        return self

    @model_validator(mode="after")
    def validate_meaningful_content(self) -> Self:
        parts = getattr(self, "parts", ())
        if not any(not part.is_empty() for part in parts):
            raise ValueError("Provider request patch message must include meaningful content")
        return self


class UserProviderRequestPatchMessage(_ProviderRequestPatchMessage):
    """User-role provider request patch message: text and text attachments only."""

    expected_role = MessageRole.USER
    parts: list[UserPatchContentPart] = Field(min_length=1, description="Provider request message parts.")


class AssistantProviderRequestPatchMessage(_ProviderRequestPatchMessage):
    """Assistant-role provider request patch message: text, text attachments, and reasoning."""

    expected_role = MessageRole.ASSISTANT
    parts: list[AssistantPatchContentPart] = Field(min_length=1, description="Provider request message parts.")


def _provider_request_patch_message_role(v: object) -> str:
    if isinstance(v, dict):
        return str(_DISCRIMINATOR_PAYLOAD.validate_python(v).get("role", ""))
    return str(getattr(v, "role", ""))


ProviderRequestPatchMessage = Annotated[
    Annotated[UserProviderRequestPatchMessage, Tag(MessageRole.USER)]
    | Annotated[AssistantProviderRequestPatchMessage, Tag(MessageRole.ASSISTANT)],
    Discriminator(_provider_request_patch_message_role),
]


class ProviderRequestPatch(BaseModel):
    """Provider-only override produced by workflow before_stream_start execution."""

    model_config = ConfigDict(extra="forbid")

    params: ChatParams | None = Field(
        default=None,
        description="Provider chat parameter patch. This does not change the DB persistence command.",
    )
    provider_request_options: ProviderRequestOptions | None = Field(
        default=None,
        description="Provider options applied only to this request and never persisted.",
    )
    request_messages: list[ProviderRequestPatchMessage] | None = Field(
        default=None,
        description="Provider-only request messages to append or replace for this stream.",
    )
    request_messages_mode: ProviderRequestPatchMode = Field(
        default=ProviderRequestPatchMode.APPEND,
        description="How request_messages should be applied to the backend-constructed provider input.",
    )


class SearchChatMessagesRequest(BaseModel):
    """Request schema for searching chat messages."""

    q: list[str] = Field(
        ...,
        min_length=1,
        description="Search query terms (AND search) across messages and session titles",
    )
    role: MessageRole | None = Field(default=None, description="Filter by message role")
    target: MessageSearchTarget | None = Field(
        default=None,
        description="Search target for matching (content or title). Omit for all targets.",
    )
    offset: int = Field(default=0, ge=0, description="Number of results to skip")
    limit: int = Field(
        default=PaginationSettings.DEFAULT_PAGE_SIZE,
        ge=1,
        le=200,
        description="Maximum results to return",
    )

    @field_validator("q")
    @classmethod
    def normalize_query(cls, values: list[str]) -> list[str]:
        """Trim terms and reject a query that contains no searchable value."""
        normalized = [value.strip() for value in values if value.strip()]
        if not normalized:
            raise ValueError("Search query cannot be empty")
        return normalized


class SearchAllChatMessagesRequest(BaseModel):
    """Request schema for user-scoped message content and session title search."""

    q: list[str] = Field(
        ...,
        min_length=1,
        description="Literal AND-search terms across the user's messages and session titles",
    )
    role: MessageRole | None = Field(default=None, description="Filter by message role")
    offset: int = Field(default=0, ge=0, description="Number of results to skip")
    limit: int = Field(
        default=PaginationSettings.DEFAULT_PAGE_SIZE,
        ge=1,
        le=200,
        description="Maximum results to return",
    )

    @field_validator("q")
    @classmethod
    def normalize_query(cls, values: list[str]) -> list[str]:
        """Trim terms and reject a query that contains no searchable value."""
        normalized = [value.strip() for value in values if value.strip()]
        if not normalized:
            raise ValueError("Search query cannot be empty")
        return normalized


class SaveChatMessageRequest(BaseModel):
    """Request schema for a single chat message to save."""

    id: MessageId | None = Field(
        default=None,
        description="Message ID. If provided and already exists, the message will be skipped.",
    )
    parent_chat_message_id: MessageId | None = Field(
        default=None,
        description="Parent message ID. When provided, the message will be linked as a child of the specified parent.",
    )
    created_at: datetime | None = Field(
        default=None,
        description="Explicit creation timestamp. When omitted, the server will assign the current UTC time.",
    )
    role: MessageRole
    parts: list[SaveContentPartRequest] = Field(
        description="Provider-neutral message parts.",
    )
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None
    continuation_source_message_id: MessageId | None = Field(
        default=None, description="Source message ID for continuation"
    )
    edited_source_message_id: MessageId | None = Field(default=None, description="Source message ID for edit")

    @model_validator(mode="after")
    def validate_message_parts(self) -> Self:
        """Accept supported persisted parts and validate per-message media constraints."""
        image_parts: list[ImagePart] = []
        audio_parts: list[InputAudioPart | OutputAudioPart] = []
        for part in self.parts:
            collect_validated_part(part, self.role, image_parts, audio_parts)

        if len(image_parts) > IMAGE_MAX_PER_MESSAGE:
            raise ValueError(f"Maximum of {IMAGE_MAX_PER_MESSAGE} image attachments exceeded per message")
        if len(audio_parts) > AUDIO_MAX_PER_MESSAGE:
            raise ValueError(f"Maximum of {AUDIO_MAX_PER_MESSAGE} audio attachment exceeded per message")

        return self


class CreateChatSessionRequest(BaseModel):
    """Request schema for creating a chat session with messages."""

    session_title: str | None = Field(default=None, description="Title for the session (for new sessions)")
    messages: list[SaveChatMessageRequest] = Field(
        description="List of messages to save to the new session",
    )


class UpdateChatSessionMessagesRequest(BaseModel):
    """Request schema for updating messages in an existing chat session."""

    expected_revision: SessionRevision = Field(description="Expected chat session revision for this mutation")
    messages: list[SaveChatMessageRequest] = Field(
        min_length=1,
        description="List of messages to save to the existing session",
    )


class DeleteChatBranchRequest(BaseModel):
    """Request schema for deleting the canonical sibling branch selected by one target."""

    expected_revision: SessionRevision = Field(description="Expected chat session revision for this mutation")
    target_message_id: MessageId = Field(
        description="One message whose canonical sibling set and descendants will be deleted",
    )


class UpdateChatSessionTitleRequest(BaseModel):
    """Request schema for updating chat session title."""

    expected_revision: SessionRevision = Field(description="Expected chat session revision for this mutation")
    title: str = Field(
        description="New title for the session",
        min_length=ChatTitleValidationSettings.MIN_LENGTH,
        max_length=ChatTitleValidationSettings.MAX_LENGTH,
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        """Validate and normalize title by trimming whitespace."""
        trimmed = v.strip()
        if len(trimmed) < ChatTitleValidationSettings.MIN_LENGTH:
            raise ValueError("Title must be at least 1 character after trimming whitespace")
        return trimmed

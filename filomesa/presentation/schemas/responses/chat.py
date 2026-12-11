"""Chat response schemas."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Discriminator, Field, Tag, TypeAdapter

from filomesa.domain.services.chat_stream_registry import ChatStreamStopStatus
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    DecisionInputPart,
    DecisionOutputPart,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
    UnknownPart,
)
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    MessageId,
    SearchIndexText,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.domain.value_objects.media_asset import OriginalFilename
from filomesa.domain.value_objects.message_role import MessageRole

_DISCRIMINATOR_PAYLOAD: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


class ImagePartResponse(ImagePart):
    """Image part response enriched with asset metadata and stable representation URLs."""

    filename: OriginalFilename | None
    original_size_bytes: ByteSize | None
    display_url: str
    full_url: str
    download_url: str
    export_relative_path: str | None = None


class InputAudioPartResponse(InputAudioPart):
    """Input audio part response enriched with asset metadata and stable representation URLs."""

    filename: OriginalFilename | None
    original_size_bytes: ByteSize | None
    display_url: str
    full_url: str
    download_url: str
    export_relative_path: str | None = None


class OutputAudioPartResponse(OutputAudioPart):
    """Output audio part response, presentation-layer extension of the domain value object."""

    export_relative_path: str | None = None


class DocumentPartResponse(DocumentPart):
    """Document part response, presentation-layer extension of the domain value object."""

    export_relative_path: str | None = None


def _response_content_part_discriminator(v: object) -> str:
    if isinstance(v, dict):
        raw = _DISCRIMINATOR_PAYLOAD.validate_python(v).get("type", "")
        part_type = str(raw)
    else:
        part_type = str(getattr(v, "type", ""))
    known_types = {item.value for item in ContentPartType}
    return part_type if part_type in known_types else "__unknown__"


ContentPartResponse = Annotated[
    Annotated[TextPart, Tag(ContentPartType.TEXT)]
    | Annotated[TextAttachmentPart, Tag(ContentPartType.TEXT_ATTACHMENT)]
    | Annotated[ImagePartResponse, Tag(ContentPartType.IMAGE)]
    | Annotated[InputAudioPartResponse, Tag(ContentPartType.INPUT_AUDIO)]
    | Annotated[OutputAudioPartResponse, Tag(ContentPartType.OUTPUT_AUDIO)]
    | Annotated[DocumentPartResponse, Tag(ContentPartType.DOCUMENT)]
    | Annotated[ReasoningPart, Tag(ContentPartType.REASONING)]
    | Annotated[DecisionInputPart, Tag(ContentPartType.DECISION_INPUT)]
    | Annotated[DecisionOutputPart, Tag(ContentPartType.DECISION_OUTPUT)]
    | Annotated[UnknownPart, Tag("__unknown__")],
    Discriminator(_response_content_part_discriminator),
]


class ChatMessageResponse(BaseModel):
    """Chat message response schema."""

    id: MessageId
    role: MessageRole
    parts: list[ContentPartResponse]
    session_id: SessionId | None
    user_id: UserId | None
    parent_chat_message_id: MessageId | None
    continuation_source_message_id: MessageId | None = None
    deleted_source_message_id: MessageId | None = None
    edited_source_message_id: MessageId | None = None
    created_at: datetime | None
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None


class StopPersistedStreamResponse(BaseModel):
    """Stop/finalize response schema.

    Returned only after the aborted stream's partial content has committed (or the
    use case has determined there was nothing to commit); see
    docs/frontend/architecture/chat/streaming.md for the contract this response backs.
    """

    session_id: SessionId
    assistant_message_id: MessageId
    status: ChatStreamStopStatus
    revision: SessionRevision
    persisted: bool


class ChatSessionResponse(BaseModel):
    """Chat session response schema."""

    id: SessionId
    user_id: UserId
    title: str | None
    created_at: datetime
    last_activity: datetime
    revision: SessionRevision
    metadata: ChatSessionMetadata | None = None
    preview: str | None = None


class ChatSessionListResponse(BaseModel):
    """Chat session list response schema."""

    sessions: list[ChatSessionResponse]
    page: int
    limit: int
    has_more: bool
    next_page: int | None
    total_count: int


class ChatTreeNode(BaseModel):
    """Tree node representing a chat message and its descendants."""

    message: ChatMessageResponse
    children: Annotated[list[ChatTreeNode], Field(default_factory=list)]


class DeleteChatSessionResponse(BaseModel):
    """Delete chat session response schema."""

    success: bool
    message: str = Field(default="Chat session deleted successfully")


class DeleteChatMessageResponse(BaseModel):
    """Delete chat message response schema."""

    message: str = Field(default="Message deleted successfully")
    deleted_message_id: MessageId
    deleted_descendant_count: int
    session_revision: SessionRevision


class DeleteChatBranchResponse(BaseModel):
    """Canonical branch delete response schema."""

    message: str = Field(default="Branch deleted successfully")
    deleted_message_ids: list[MessageId]
    deleted_descendant_count: int
    session_revision: SessionRevision


class SaveChatSessionResponse(BaseModel):
    """Save chat session response schema."""

    session: ChatSessionResponse
    saved_message_count: int
    saved_messages: list[ChatMessageResponse]


class UpdateChatSessionTitleResponse(BaseModel):
    """Update chat session title response schema."""

    session: ChatSessionResponse


class SearchChatMessageResult(BaseModel):
    """A single chat message search result, with a search-index snippet."""

    message: ChatMessageResponse
    snippet: SearchIndexText


class SearchChatMessagesResponse(BaseModel):
    """Search chat messages response schema."""

    results: list[SearchChatMessageResult]
    total_count: int
    offset: int
    limit: int


class CrossSessionSearchChatMessageResult(BaseModel):
    """A cross-session content-or-title hit: one representative message per matching session."""

    message: ChatMessageResponse
    snippet: SearchIndexText
    session_id: SessionId
    session_title: str | None


class CrossSessionSearchChatMessagesResponse(BaseModel):
    """Paginated response for user-scoped cross-session content and title search."""

    results: list[CrossSessionSearchChatMessageResult]
    total_count: int
    offset: int
    limit: int

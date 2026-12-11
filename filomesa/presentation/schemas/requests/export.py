"""Chat archive transfer request schemas."""

from datetime import datetime
from typing import Self

from pydantic import BaseModel, Field, model_validator

from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DecisionInputPart,
    DecisionOutputPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    ReasoningPart,
)
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.media_constraints import AUDIO_MAX_PER_MESSAGE, IMAGE_MAX_PER_MESSAGE
from filomesa.domain.value_objects.message_role import MessageRole


class ExportSessionsZipRequest(BaseModel):
    """Request body for exporting multiple chat sessions as one ZIP archive."""

    session_ids: list[SessionId] = Field(
        min_length=1,
        description="Session IDs to include in the synchronous ZIP export",
    )


def _validate_transient_part_role(part: ContentPart, role: MessageRole) -> None:
    """Gate only the part types persisted messages also gate by role.

    Deliberately narrower than collect_validated_part (used by
    SaveChatMessageRequest): that helper rejects any part type it does not
    recognize, which is correct for the persisted save path but wrong here.
    01-01.md requires every ContentPart -- including OutputAudioPart/
    DocumentPart (not yet byte-exportable) and UnknownPart (future/unknown
    types) -- to survive untouched in the transient document. Only
    ReasoningPart and OutputAudioPart keep their existing assistant-only
    role gate, and Decision parts keep their user/assistant role gate; every other part type (including DocumentPart and
    UnknownPart) is accepted for any role.
    """
    if isinstance(part, ReasoningPart) and role != MessageRole.ASSISTANT:
        raise ValueError("Reasoning parts are only allowed for assistant messages")
    if isinstance(part, OutputAudioPart) and role != MessageRole.ASSISTANT:
        raise ValueError("Output audio parts are only allowed for assistant messages")
    if isinstance(part, DecisionInputPart) and role != MessageRole.USER:
        raise ValueError("Decision input parts are only allowed for user messages")
    if isinstance(part, DecisionOutputPart) and role != MessageRole.ASSISTANT:
        raise ValueError("Decision output parts are only allowed for assistant messages")


class ExportTemporaryChatMessage(BaseModel):
    """A single transient chat message snapshot, never persisted.

    Mirrors SaveChatMessageRequest's field set except session_id/user_id
    (server-assigned to the synthetic transient session) and
    deleted_source_message_id (not applicable to an unpersisted snapshot).
    Applies the same assistant-only role gate persisted messages apply to
    ReasoningPart/OutputAudioPart and the same per-message image/audio
    attachment count limits, but -- unlike SaveChatMessageRequest -- accepts
    every ContentPart type (including DocumentPart and UnknownPart) so the
    "preserve all ContentParts, never guess" contract in 01-01.md holds.
    """

    id: MessageId
    parent_chat_message_id: MessageId | None = None
    created_at: datetime
    role: MessageRole
    parts: list[ContentPart] = Field(description="Provider-neutral message parts.")
    continuation_source_message_id: MessageId | None = None
    edited_source_message_id: MessageId | None = None
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None

    @model_validator(mode="after")
    def validate_message_parts(self) -> Self:
        """Validate role gates and per-message media attachment counts, preserving all part types."""
        image_count = 0
        audio_count = 0
        for part in self.parts:
            _validate_transient_part_role(part, self.role)
            if isinstance(part, ImagePart):
                image_count += 1
            if isinstance(part, (InputAudioPart, OutputAudioPart)):
                audio_count += 1

        if image_count > IMAGE_MAX_PER_MESSAGE:
            raise ValueError(f"Maximum of {IMAGE_MAX_PER_MESSAGE} image attachments exceeded per message")
        if audio_count > AUDIO_MAX_PER_MESSAGE:
            raise ValueError(f"Maximum of {AUDIO_MAX_PER_MESSAGE} audio attachment exceeded per message")

        return self


class ExportTemporaryChatRequest(BaseModel):
    """Request body for exporting an unpersisted tempchat snapshot."""

    session_title: str | None = Field(default=None, description="Title for the synthetic transient session")
    messages: list[ExportTemporaryChatMessage] = Field(description="Active-path message snapshot to export")

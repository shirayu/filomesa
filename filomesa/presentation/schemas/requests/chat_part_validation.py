"""Validation helpers for persisted chat message content parts."""

from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DecisionInputPart,
    DecisionOutputPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.message_role import MessageRole


def collect_validated_part(
    part: ContentPart,
    role: MessageRole,
    image_parts: list[ImagePart],
    audio_parts: list[InputAudioPart | OutputAudioPart],
) -> None:
    """Validate a part's role and collect media parts for count limits."""
    if isinstance(part, (TextPart, TextAttachmentPart)):
        return
    if isinstance(part, ReasoningPart):
        if role == MessageRole.ASSISTANT:
            return
        raise ValueError("Reasoning parts are only allowed for assistant messages")
    if isinstance(part, DecisionInputPart):
        if role == MessageRole.USER:
            return
        raise ValueError("Decision input parts are only allowed for user messages")
    if isinstance(part, DecisionOutputPart):
        if role == MessageRole.ASSISTANT:
            return
        raise ValueError("Decision output parts are only allowed for assistant messages")
    if isinstance(part, ImagePart):
        image_parts.append(part)
        return
    if isinstance(part, InputAudioPart):
        audio_parts.append(part)
        return
    if isinstance(part, OutputAudioPart):
        if role == MessageRole.ASSISTANT:
            audio_parts.append(part)
            return
        raise ValueError("Output audio parts are only allowed for assistant messages")
    raise ValueError("This part type is not accepted for the message role")

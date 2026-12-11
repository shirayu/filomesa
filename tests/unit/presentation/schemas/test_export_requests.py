"""Tests for ExportTemporaryChatMessage validation.

Covers the role gates and per-message media attachment limits in
presentation/schemas/requests/export.py, which are deliberately narrower
than SaveChatMessageRequest's validator (see _validate_transient_part_role's
docstring): only ReasoningPart/OutputAudioPart are role-gated here, and every
other part type is accepted for any role.
"""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    ImagePart,
    OutputAudioPart,
    ReasoningPart,
)
from filomesa.domain.value_objects.media_constraints import AUDIO_MAX_PER_MESSAGE
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.requests.export import ExportTemporaryChatMessage


def _image_part(index: int) -> ImagePart:
    return ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=uuid.UUID(int=index))


class TestExportTemporaryChatMessageRoleGates:
    def test_rejects_reasoning_part_for_non_assistant_role(self) -> None:
        with pytest.raises(ValueError, match="Reasoning parts are only allowed for assistant messages"):
            ExportTemporaryChatMessage(
                id=uuid.uuid4(),
                parent_chat_message_id=None,
                created_at=datetime.now(UTC),
                role=MessageRole.USER,
                parts=[ReasoningPart(type=ContentPartType.REASONING, thinking="thinking...")],
            )

    def test_rejects_output_audio_part_for_non_assistant_role(self) -> None:
        with pytest.raises(ValueError, match="Output audio parts are only allowed for assistant messages"):
            ExportTemporaryChatMessage(
                id=uuid.uuid4(),
                parent_chat_message_id=None,
                created_at=datetime.now(UTC),
                role=MessageRole.USER,
                parts=[
                    OutputAudioPart(
                        type=ContentPartType.OUTPUT_AUDIO, media_asset_id=uuid.uuid4(), media_type="audio/wav"
                    )
                ],
            )


class TestExportTemporaryChatMessageAttachmentLimits:
    def test_rejects_more_than_five_image_parts(self) -> None:
        with pytest.raises(ValueError, match="Maximum of 5 image attachments exceeded per message"):
            ExportTemporaryChatMessage(
                id=uuid.uuid4(),
                parent_chat_message_id=None,
                created_at=datetime.now(UTC),
                role=MessageRole.USER,
                parts=[_image_part(index) for index in range(6)],
            )

    def test_accepts_exactly_five_image_parts(self) -> None:
        message = ExportTemporaryChatMessage(
            id=uuid.uuid4(),
            parent_chat_message_id=None,
            created_at=datetime.now(UTC),
            role=MessageRole.USER,
            parts=[_image_part(index) for index in range(5)],
        )

        assert len(message.parts) == 5

    def test_rejects_more_than_audio_max_per_message(self) -> None:
        with pytest.raises(
            ValueError, match=f"Maximum of {AUDIO_MAX_PER_MESSAGE} audio attachment exceeded per message"
        ):
            ExportTemporaryChatMessage(
                id=uuid.uuid4(),
                parent_chat_message_id=None,
                created_at=datetime.now(UTC),
                role=MessageRole.ASSISTANT,
                parts=[
                    OutputAudioPart(
                        type=ContentPartType.OUTPUT_AUDIO, media_asset_id=uuid.UUID(int=index), media_type="audio/wav"
                    )
                    for index in range(AUDIO_MAX_PER_MESSAGE + 1)
                ],
            )

"""Tests for role-sensitive content-part validation."""

import uuid

import pytest

from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    DocumentPart,
    InputAudioPart,
    OutputAudioPart,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.requests.chat_part_validation import collect_validated_part


def test_assistant_output_audio_is_collected() -> None:
    part = OutputAudioPart(
        type=ContentPartType.OUTPUT_AUDIO,
        media_asset_id=uuid.UUID("00000000-0000-4000-8000-000000000001"),
        media_type="audio/mpeg",
    )
    audio_parts: list[InputAudioPart | OutputAudioPart] = []
    collect_validated_part(part, MessageRole.ASSISTANT, [], audio_parts)
    assert audio_parts == [part]


def test_user_output_audio_is_rejected() -> None:
    part = OutputAudioPart(
        type=ContentPartType.OUTPUT_AUDIO,
        media_asset_id=uuid.UUID("00000000-0000-4000-8000-000000000001"),
        media_type="audio/mpeg",
    )
    with pytest.raises(ValueError, match="only allowed for assistant"):
        collect_validated_part(part, MessageRole.USER, [], [])


def test_part_types_outside_the_message_contract_are_rejected() -> None:
    document = DocumentPart(
        type=ContentPartType.DOCUMENT,
        media_asset_id=uuid.UUID("00000000-0000-4000-8000-000000000001"),
        media_type="application/pdf",
    )
    with pytest.raises(ValueError, match="not accepted for the message role"):
        collect_validated_part(document, MessageRole.USER, [], [])

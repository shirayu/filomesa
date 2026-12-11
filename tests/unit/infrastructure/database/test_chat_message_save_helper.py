"""Focused tests for media-part validation in the chat save adapter."""

import uuid

from filomesa.domain.value_objects.content_part import ContentPartType, OutputAudioPart
from filomesa.domain.value_objects.media_asset import (
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
)
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.repositories.chat_message_save_helper import (
    _validate_part_against_asset,
)


def test_output_audio_part_accepts_audio_asset_without_input_format_validation() -> None:
    part = OutputAudioPart(
        type=ContentPartType.OUTPUT_AUDIO,
        media_asset_id=uuid.uuid4(),
        media_type="audio/mpeg",
    )
    asset = MediaAssetModel(
        owner_user_id=uuid.uuid4(),
        source=MediaSource.GENERATED,
        purpose=MediaPurpose.AUDIO,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
    )

    assert _validate_part_against_asset(part, asset, "audio/mpeg") is None

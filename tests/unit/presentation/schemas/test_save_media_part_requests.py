"""Save input accepts image/input-audio parts as asset references only."""

import uuid

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    TextPart,
)
from filomesa.presentation.mappers import build_domain_messages, to_domain_part, to_save_part_request
from filomesa.presentation.schemas.requests.chat import (
    SaveChatMessageRequest,
    SaveImagePartRequest,
    SaveInputAudioPartRequest,
)

_ASSET_ID = str(uuid.UUID(int=1))

_IMAGE_RAW: dict[str, object] = {"type": "image", "media_type": "image/jpeg", "media_asset_id": _ASSET_ID}
_AUDIO_RAW: dict[str, object] = {
    "type": "input_audio",
    "media_type": "audio/wav",
    "format": "wav",
    "media_asset_id": _ASSET_ID,
}


@pytest.mark.parametrize("raw", [_IMAGE_RAW, _AUDIO_RAW], ids=["image", "input_audio"])
@pytest.mark.parametrize("removed_field", ["filename", "original_size_bytes"])
def test_each_removed_field_is_rejected_independently(raw: dict[str, object], removed_field: str) -> None:
    value: object = "name.bin" if removed_field == "filename" else 42

    with pytest.raises(ValidationError) as exc_info:
        SaveChatMessageRequest.model_validate({"role": "user", "parts": [{**raw, removed_field: value}]})

    assert [error["loc"][-1] for error in exc_info.value.errors()] == [removed_field]


@pytest.mark.parametrize("raw", [_IMAGE_RAW, _AUDIO_RAW], ids=["image", "input_audio"])
def test_reference_only_media_parts_are_accepted(raw: dict[str, object]) -> None:
    request = SaveChatMessageRequest.model_validate({"role": "user", "parts": [raw]})

    assert request.parts[0].type == raw["type"]


def test_document_parts_remain_rejected_at_save_input() -> None:
    document = {"type": "document", "media_type": "application/pdf", "media_asset_id": _ASSET_ID}

    with pytest.raises(ValidationError):
        SaveChatMessageRequest.model_validate({"role": "user", "parts": [document]})


def test_save_requests_convert_to_reference_only_domain_parts_and_back() -> None:
    request = SaveChatMessageRequest.model_validate({"role": "user", "parts": [_IMAGE_RAW, _AUDIO_RAW]})

    (message,) = build_domain_messages([request])

    image, audio = message.parts
    assert type(image) is ImagePart
    assert type(audio) is InputAudioPart
    assert [type(to_save_part_request(part)) for part in message.parts] == [
        SaveImagePartRequest,
        SaveInputAudioPartRequest,
    ]
    assert [to_domain_part(to_save_part_request(part)) for part in message.parts] == [image, audio]


def test_domain_parts_the_save_contract_rejects_cannot_be_projected_to_requests() -> None:
    document = DocumentPart(
        type=ContentPartType.DOCUMENT,
        media_asset_id=uuid.UUID(int=1),
        media_type="application/pdf",
    )

    with pytest.raises(AppException, match="not accepted by the save contract"):
        to_save_part_request(document)


def test_parts_shared_with_the_save_contract_are_projected_unchanged() -> None:
    text = TextPart(type=ContentPartType.TEXT, text="hello")
    output_audio = OutputAudioPart(
        type=ContentPartType.OUTPUT_AUDIO,
        media_asset_id=uuid.UUID(int=2),
        media_type="audio/mpeg",
    )

    assert to_save_part_request(text) is text
    assert to_save_part_request(output_audio) is output_audio

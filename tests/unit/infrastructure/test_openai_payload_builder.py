import uuid

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderAudioPart, ProviderImagePart, ProviderMessage
from filomesa.infrastructure.providers.openai_payload_builder import prepare_openai_api_messages


def test_prepare_openai_api_messages_various() -> None:
    """Provider media becomes data-URL blocks, reasoning is skipped, text-only messages stay plain text."""
    part_text = TextPart(type=ContentPartType.TEXT, text="hello")
    part_img = ProviderImagePart(data=b"image_data", content_type="image/jpeg")
    part_reasoning = ReasoningPart(type=ContentPartType.REASONING, thinking="thinking")
    msg = ProviderMessage(role=MessageRole.ASSISTANT, parts=[part_text, part_img, part_reasoning])

    res = prepare_openai_api_messages([msg])
    assert res == [
        {
            "role": "assistant",
            "content": [
                {"type": "text", "text": "hello"},
                {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,aW1hZ2VfZGF0YQ=="}},
            ],
        }
    ]

    msg_no_img = ProviderMessage(role=MessageRole.USER, parts=[part_text])
    assert prepare_openai_api_messages([msg_no_img]) == [{"role": "user", "content": "hello"}]


def test_prepare_openai_api_messages_uses_part_content_type() -> None:
    msg = ProviderMessage(
        role=MessageRole.USER, parts=[ProviderImagePart(data=b"preresolved_bytes", content_type="image/png")]
    )

    res = prepare_openai_api_messages([msg])

    assert res[0]["content"][0]["image_url"]["url"] == "data:image/png;base64,cHJlcmVzb2x2ZWRfYnl0ZXM="


def test_prepare_openai_api_messages_includes_text_attachment_with_image() -> None:
    """TextAttachmentPart content must reach the payload alongside media."""
    part_text = TextPart(type=ContentPartType.TEXT, text="hello")
    part_attachment = TextAttachmentPart(
        type=ContentPartType.TEXT_ATTACHMENT, filename="notes.txt", text="attached file body"
    )
    part_img = ProviderImagePart(data=b"preresolved_bytes", content_type="image/jpeg")
    msg = ProviderMessage(role=MessageRole.USER, parts=[part_text, part_attachment, part_img])

    res = prepare_openai_api_messages([msg])

    assert res[0]["content"][0] == {"type": "text", "text": "hello"}
    assert res[0]["content"][1] == {"type": "text", "text": "notes.txt:\nattached file body"}
    assert res[0]["content"][2]["type"] == "image_url"


def test_prepare_openai_api_messages_includes_text_attachment_without_image() -> None:
    """TextAttachmentPart content must reach the payload via the text-only fallback."""
    part_attachment = TextAttachmentPart(
        type=ContentPartType.TEXT_ATTACHMENT, filename="notes.txt", text="attached file body"
    )
    msg = ProviderMessage(role=MessageRole.USER, parts=[part_attachment])

    res = prepare_openai_api_messages([msg])

    assert res[0]["content"] == "attached file body"


def test_prepare_openai_api_messages_includes_input_audio_block() -> None:
    msg = ProviderMessage(
        role=MessageRole.USER, parts=[ProviderAudioPart(data=b"audio-bytes", content_type="audio/wav")]
    )

    res = prepare_openai_api_messages([msg])

    assert res[0]["content"] == [
        {
            "type": "input_audio",
            "input_audio": {"data": "YXVkaW8tYnl0ZXM=", "format": "wav"},
        }
    ]


def test_prepare_openai_api_messages_rejects_message_with_only_excluded_content() -> None:
    """A message whose only content is response-only (reasoning) must be rejected, not sent as an empty payload."""
    part_reasoning = ReasoningPart(type=ContentPartType.REASONING, thinking="private plan")
    msg = ProviderMessage(role=MessageRole.ASSISTANT, parts=[part_reasoning])

    with pytest.raises(AppException) as exc_info:
        prepare_openai_api_messages([msg])

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_prepare_openai_api_messages_rejects_message_with_only_empty_text() -> None:
    """A text-only message whose text is empty has no provider-sendable content."""
    msg = ProviderMessage(role=MessageRole.USER, parts=[TextPart(type=ContentPartType.TEXT, text="")])

    with pytest.raises(AppException) as exc_info:
        prepare_openai_api_messages([msg])

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_prepare_openai_api_messages_rejects_unsupported_part_type() -> None:
    """Parts outside the accepted/excluded vocabulary (e.g. response-only OutputAudioPart/DocumentPart)
    must be rejected instead of silently skipped."""
    part_output_audio = OutputAudioPart(
        type=ContentPartType.OUTPUT_AUDIO,
        media_asset_id=uuid.uuid4(),
        media_type="audio/wav",
    )
    msg = ProviderMessage(role=MessageRole.ASSISTANT, parts=[part_output_audio])

    with pytest.raises(AppException) as exc_info:
        prepare_openai_api_messages([msg])

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

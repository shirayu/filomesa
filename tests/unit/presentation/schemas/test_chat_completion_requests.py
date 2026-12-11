"""Tests for chat completion request schema content-part validation."""

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.presentation.schemas.requests.chat_completion import (
    ChatCompletionRequestMessage,
    WireContentPartType,
    WireImageUrlContentPart,
    WireInputAudioContentPart,
    WireTextContentPart,
    _wire_content_part_discriminator,
)


class TestWireContentPartTypeValidation:
    """Each closed wire content part rejects a type value that does not match its class."""

    def test_text_part_rejects_mismatched_type(self) -> None:
        with pytest.raises(AppException, match="part type must be text"):
            WireTextContentPart.model_validate({"type": "image_url", "text": "hi"})

    def test_image_url_part_rejects_mismatched_type(self) -> None:
        with pytest.raises(AppException, match="part type must be image_url"):
            WireImageUrlContentPart.model_validate({"type": "text", "image_url": {"url": "https://example.com/x.png"}})

    def test_input_audio_part_rejects_mismatched_type(self) -> None:
        with pytest.raises(AppException, match="part type must be input_audio"):
            WireInputAudioContentPart.model_validate({"type": "text", "input_audio": {"data": "abc", "format": "wav"}})


class TestWireContentPartDiscriminator:
    """The discriminator function reads `type` from both dict and model-instance payloads."""

    def test_dict_payload_with_type_returns_the_type(self) -> None:
        assert _wire_content_part_discriminator({"type": "text"}) == "text"

    def test_dict_payload_without_type_returns_none(self) -> None:
        assert _wire_content_part_discriminator({"foo": "bar"}) is None

    def test_model_instance_returns_its_type(self) -> None:
        part = WireTextContentPart(type=WireContentPartType.TEXT, text="hi")

        assert _wire_content_part_discriminator(part) == "text"

    def test_object_without_type_attribute_returns_the_string_none(self) -> None:
        """Non-dict payloads fall back to str(getattr(...)), so a missing type stringifies to "None"."""
        assert _wire_content_part_discriminator(object()) == "None"


class TestChatCompletionRequestMessageMeaningfulContent:
    """Messages must carry non-empty text, an image, or audio in either content shape."""

    def test_accepts_non_blank_string_content(self) -> None:
        message = ChatCompletionRequestMessage(role=MessageRole.USER, content="hello")

        assert message.content == "hello"

    def test_rejects_blank_string_content(self) -> None:
        with pytest.raises(ValidationError, match="empty-text-only content is rejected"):
            ChatCompletionRequestMessage(role=MessageRole.USER, content="   ")

    def test_accepts_list_content_with_non_blank_text_part(self) -> None:
        message = ChatCompletionRequestMessage.model_validate(
            {"role": MessageRole.USER, "content": [{"type": "text", "text": "hi"}]}
        )

        assert isinstance(message.content, list)

    def test_accepts_list_content_with_image_part_and_blank_text(self) -> None:
        message = ChatCompletionRequestMessage.model_validate(
            {
                "role": MessageRole.USER,
                "content": [
                    {"type": "text", "text": "   "},
                    {"type": "image_url", "image_url": {"url": "https://example.com/x.png"}},
                ],
            }
        )

        assert len(message.content) == 2

    def test_accepts_list_content_with_audio_part(self) -> None:
        message = ChatCompletionRequestMessage.model_validate(
            {
                "role": MessageRole.USER,
                "content": [{"type": "input_audio", "input_audio": {"data": "abc", "format": "wav"}}],
            }
        )

        assert isinstance(message.content, list)

    def test_rejects_list_content_with_only_blank_text_parts(self) -> None:
        with pytest.raises(ValidationError, match="must include non-empty text, an image, or audio"):
            ChatCompletionRequestMessage.model_validate(
                {"role": MessageRole.USER, "content": [{"type": "text", "text": "   "}]}
            )

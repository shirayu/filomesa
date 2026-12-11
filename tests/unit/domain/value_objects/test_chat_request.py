"""Tests for chat request value objects."""

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_request import (
    ChatCompletionParameters,
    ChatCompletionRequest,
    ChatStreamRequest,
    ProviderRequestMessage,
)
from filomesa.domain.value_objects.content_part import ImagePart, InputAudioPart, TextPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.provider_message import ProviderMessage


class TestChatCompletionRequest:
    """Tests covering ChatCompletionRequest validation."""

    def test_chat_params_dict_is_converted_to_value_object(self) -> None:
        request = ChatCompletionRequest(
            messages=[],
            model="test-model",
            chat_params=ChatParams.model_validate({"temperature": 0.7, "seed": 42}),
        )

        assert isinstance(request.chat_params, ChatParams)
        assert request.chat_params.temperature == 0.7
        assert request.chat_params.seed == 42

    def test_invalid_chat_params_are_rejected(self) -> None:
        with pytest.raises(ValidationError):
            ChatCompletionRequest(
                messages=[],
                model="test-model",
                chat_params=ChatParams.model_validate({"temperature": 3.0}),
            )


class TestChatCompletionParameters:
    """Tests covering use-case input parameter validation."""

    def test_removed_provider_field_is_rejected(self) -> None:
        with pytest.raises(ValidationError, match="provider field is not supported"):
            ChatCompletionParameters.model_validate({"provider": "openai"})


class TestChatStreamRequest:
    """Tests covering ChatStreamRequest validators."""

    def test_stream_flag_forced_true_from_raw_dict(self) -> None:
        """Providing stream=False still results in True, guaranteeing streaming semantics."""
        request = ChatStreamRequest(
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Ping")],
            model="test-model",
            stream=False,
        )

        assert request.stream is True

    def test_model_validate_handles_existing_instance(self) -> None:
        """Re-validating an existing instance triggers the non-dict fallback branch."""
        original = ChatStreamRequest(
            messages=[ProviderMessage(role=MessageRole.USER, text_content="Ping again")],
            model="test-model",
            stream=True,
        )

        cloned = ChatStreamRequest.model_validate(original)

        assert cloned.stream is True
        assert cloned.messages == original.messages

    def test_ensure_stream_enabled_handles_non_dict_payload(self) -> None:
        """Non-dict payloads are normalized by forcing the stream flag."""
        completion = ChatCompletionRequest(
            messages=[ProviderMessage(role=MessageRole.USER, text_content="non dict input")],
            model="completion-model",
            stream=False,
        )

        normalized: object = ChatStreamRequest.ensure_stream_enabled(completion)  # pyright: ignore[reportCallIssue, reportUnknownMemberType, reportUnknownVariableType] - Pydantic validator descriptor is callable at runtime

        assert normalized == {"stream": True}


class TestProviderRequestMessage:
    """Tests covering ProviderRequestMessage multimodal normalization."""

    def test_model_validate_returns_non_dict_input_unchanged(self) -> None:
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="hello")

        normalized: object = ProviderRequestMessage.populate_text_content(message)  # pyright: ignore[reportCallIssue, reportUnknownMemberType, reportUnknownVariableType] - Pydantic validator descriptor is callable at runtime

        assert normalized is message

    def test_content_alias_is_extracted_to_text_content_and_raw_content(self) -> None:
        message = ProviderRequestMessage.model_validate(
            {
                "role": MessageRole.USER,
                "content": [
                    {"type": "text", "text": "first"},
                    {"type": "image_url", "image_url": {"url": "media/user/messages/message/part/original.png"}},
                    {"type": "text", "text": "second"},
                    {"type": "text", "text": 123},
                ],
            }
        )

        assert message.text_content == "first\nsecond"
        assert isinstance(message.raw_content, list)

    def test_text_content_without_content_alias_is_preserved_as_raw_content(self) -> None:
        message = ProviderRequestMessage.model_validate({"role": MessageRole.USER, "text_content": "plain"})

        assert message.text_content == "plain"
        assert message.raw_content == "plain"

    def test_payload_without_content_or_text_content_leaves_defaults(self) -> None:
        message = ProviderRequestMessage.model_validate({"role": MessageRole.USER})

        assert message.text_content == ""
        assert message.raw_content is None

    def test_extract_text_falls_back_to_string_for_unknown_content(self) -> None:
        assert ProviderRequestMessage._extract_text({"unexpected": "shape"}) == "{'unexpected': 'shape'}"
        assert ProviderRequestMessage._extract_text(["ignored"]) == ""

    def test_to_domain_parts_falls_back_to_text_part_when_raw_content_missing(self) -> None:
        message = ProviderRequestMessage.model_construct(
            role=MessageRole.USER,
            text_content="plain",
            raw_content=None,
        )

        parts = message.to_domain_parts()

        assert len(parts) == 1
        assert isinstance(parts[0], TextPart)
        assert parts[0].text == "plain"

    def test_to_domain_parts_parses_text_and_image_parts(self) -> None:
        asset_id = "00000000-0000-0000-0000-000000000004"
        message = ProviderRequestMessage.model_validate(
            {
                "role": MessageRole.USER,
                "content": [
                    {"type": "text", "text": "caption"},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": asset_id,
                        },
                    },
                ],
            }
        )

        parts = message.to_domain_parts()

        assert len(parts) == 2
        assert isinstance(parts[0], TextPart)
        assert parts[0].text == "caption"
        assert isinstance(parts[1], ImagePart)
        assert parts[1].media_type == "image/jpeg"
        assert str(parts[1].media_asset_id) == asset_id

    def test_to_domain_parts_rejects_malformed_known_part_instead_of_dropping(self) -> None:
        """Regression: a malformed image_url item must fail closed, not vanish alongside valid parts."""
        message = ProviderRequestMessage.model_validate(
            {
                "role": MessageRole.USER,
                "content": [
                    {"type": "text", "text": "caption"},
                    {"type": "image_url", "image_url": {"url": 123}},
                ],
            }
        )

        with pytest.raises(AppException) as exc_info:
            message.to_domain_parts()

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    def test_to_domain_parts_rejects_unknown_part_type_instead_of_dropping(self) -> None:
        """Regression: an unknown part type must fail closed, not silently vanish (the input_audio bug class)."""
        message = ProviderRequestMessage.model_validate(
            {
                "role": MessageRole.USER,
                "content": [
                    {"type": "text", "text": "caption"},
                    {"type": "unknown"},
                ],
            }
        )

        with pytest.raises(AppException) as exc_info:
            message.to_domain_parts()

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    def test_to_domain_parts_rejects_empty_content_list(self) -> None:
        message = ProviderRequestMessage.model_validate({"role": MessageRole.USER, "content": []})

        with pytest.raises(AppException) as exc_info:
            message.to_domain_parts()

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    def test_parse_image_part_invalid_uuid_yields_fallback_asset_id(self) -> None:
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="")
        part = message._parse_image_part({"url": "invalid-uuid"})

        assert isinstance(part, ImagePart)
        assert str(part.media_asset_id) == "00000000-0000-0000-0000-000000000000"

    def test_determine_mime_type(self) -> None:
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="")
        assert message._determine_mime_type("data:image/png;base64,xxxx") == "image/png"
        assert message._determine_mime_type("data:invalid") == "image/jpeg"
        assert message._determine_mime_type("http://example.com/image.png") == "image/png"
        assert message._determine_mime_type("http://example.com/image.webp") == "image/webp"
        assert message._determine_mime_type("http://example.com/image.jpg") == "image/jpeg"
        assert message._determine_mime_type("http://example.com/image.unknown") == "image/jpeg"
        assert message._determine_mime_type("http://example.com/image") == "image/jpeg"

    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            ("data:image/png;not-base64,xxxx", "image/jpeg"),
            ("data:image/png;base64,xxxx;metadata", "image/png"),
            ("https://example.com/image.JPG", "image/jpeg"),
            ("https://example.com/image.jp-", "image/jpeg"),
            ("https://example.com/image.png?download=1", "image/jpeg"),
        ],
    )
    def test_determine_mime_type_keeps_boundary_behavior(self, url: str, expected: str) -> None:
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="")

        assert message._determine_mime_type(url) == expected

    def test_to_domain_parts_parses_input_audio_part(self) -> None:
        """Regression: input_audio content items must survive to_domain_parts() instead of being dropped."""
        asset_id = "00000000-0000-0000-0000-000000000005"
        message = ProviderRequestMessage.model_validate(
            {
                "role": MessageRole.USER,
                "content": [
                    {"type": "text", "text": "transcribe this"},
                    {
                        "type": "input_audio",
                        "input_audio": {"data": asset_id, "format": "wav"},
                    },
                ],
            }
        )

        parts = message.to_domain_parts()

        assert len(parts) == 2
        assert isinstance(parts[0], TextPart)
        assert isinstance(parts[1], InputAudioPart)
        assert str(parts[1].media_asset_id) == asset_id
        assert parts[1].format == "wav"

    def test_parse_input_audio_part_invalid_uuid_yields_fallback_asset_id(self) -> None:
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="")
        part = message._parse_input_audio_part({"data": "invalid-uuid", "format": "wav"})

        assert isinstance(part, InputAudioPart)
        assert str(part.media_asset_id) == "00000000-0000-0000-0000-000000000000"

    def test_parse_input_audio_part_missing_fields_raises_field_invalid(self) -> None:
        message = ProviderRequestMessage(role=MessageRole.USER, text_content="")

        with pytest.raises(AppException) as missing_data:
            message._parse_input_audio_part({"format": "wav"})
        assert missing_data.value.error_code == ValidationErrorCode.FIELD_INVALID

        with pytest.raises(AppException) as missing_format:
            message._parse_input_audio_part({"data": "00000000-0000-0000-0000-000000000005"})
        assert missing_format.value.error_code == ValidationErrorCode.FIELD_INVALID

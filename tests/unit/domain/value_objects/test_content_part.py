"""Tests for ContentPart value objects — is_empty() and type discriminator."""

import pytest
from pydantic import TypeAdapter, ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    DocumentPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
    UnknownPart,
)
from filomesa.domain.value_objects.content_part_operations import (
    extract_search_text,
    parse_content_part,
    semantic_content_parts,
)
from filomesa.domain.value_objects.identifiers import TextAttachmentFilename, generate_media_asset_id


class TestImagePartIsEmpty:
    def test_reference_parts_do_not_declare_asset_metadata_fields(self) -> None:
        for part_type in (ImagePart, InputAudioPart):
            assert "filename" not in part_type.model_fields
            assert "original_size_bytes" not in part_type.model_fields

    @pytest.mark.parametrize(
        "raw",
        [
            {
                "type": "image",
                "media_asset_id": "00000000-0000-4000-8000-000000000001",
                "media_type": "image/jpeg",
                "filename": "legacy.jpg",
                "original_size_bytes": 42,
            },
            {
                "type": "input_audio",
                "media_asset_id": "00000000-0000-4000-8000-000000000002",
                "media_type": "audio/wav",
                "format": "wav",
                "filename": "legacy.wav",
                "original_size_bytes": 42,
            },
        ],
    )
    def test_persisted_json_with_legacy_metadata_is_read_and_reserialized_without_it(
        self, raw: dict[str, object]
    ) -> None:
        part = parse_content_part(raw)

        dumped = part.model_dump(mode="json")

        assert "filename" not in dumped
        assert "original_size_bytes" not in dumped

    def test_not_empty_when_media_asset_id_and_media_type_present(self) -> None:
        part = ImagePart(
            type=ContentPartType.IMAGE,
            media_asset_id=generate_media_asset_id(),
            media_type="image/jpeg",
        )
        assert part.is_empty() is False

    def test_empty_when_media_type_is_empty(self) -> None:
        part = ImagePart(
            type=ContentPartType.IMAGE,
            media_asset_id=generate_media_asset_id(),
            media_type="",
        )
        assert part.is_empty() is True


class TestInputAudioPartIsEmpty:
    def test_not_empty_when_media_asset_id_and_media_type_present(self) -> None:
        part = InputAudioPart(
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=generate_media_asset_id(),
            media_type="audio/wav",
            format="wav",
        )
        assert part.is_empty() is False

    def test_empty_media_asset_id_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id="",  # pyright: ignore[reportArgumentType]  # intentional invalid type to test validator
                media_type="audio/wav",
                format="wav",
            )

    def test_empty_when_media_type_is_empty(self) -> None:
        part = InputAudioPart(
            type=ContentPartType.INPUT_AUDIO,
            media_asset_id=generate_media_asset_id(),
            media_type="",
            format="wav",
        )
        assert part.is_empty() is True


class TestOutputAudioPartIsEmpty:
    def test_not_empty_when_media_asset_id_and_media_type_present(self) -> None:
        part = OutputAudioPart(
            type=ContentPartType.OUTPUT_AUDIO,
            media_asset_id=generate_media_asset_id(),
            media_type="audio/wav",
        )
        assert part.is_empty() is False

    def test_empty_media_asset_id_is_rejected(self) -> None:
        with pytest.raises(ValueError):
            OutputAudioPart(
                type=ContentPartType.OUTPUT_AUDIO,
                media_asset_id="",  # pyright: ignore[reportArgumentType]  # intentional invalid type to test validator
                media_type="audio/wav",
            )

    def test_empty_when_media_type_is_empty(self) -> None:
        part = OutputAudioPart(
            type=ContentPartType.OUTPUT_AUDIO,
            media_asset_id=generate_media_asset_id(),
            media_type="",
        )
        assert part.is_empty() is True


class TestDocumentPartIsEmpty:
    def test_not_empty_when_media_asset_id_and_media_type_present(self) -> None:
        part = DocumentPart(
            type=ContentPartType.DOCUMENT,
            media_asset_id=generate_media_asset_id(),
            media_type="application/pdf",
        )
        assert part.is_empty() is False

    def test_empty_media_asset_id_is_rejected(self) -> None:
        with pytest.raises(ValidationError):
            DocumentPart(
                type=ContentPartType.DOCUMENT,
                media_asset_id="",  # pyright: ignore[reportArgumentType]  # intentional invalid type to test validator
                media_type="application/pdf",
            )

    def test_empty_when_media_type_is_empty(self) -> None:
        part = DocumentPart(
            type=ContentPartType.DOCUMENT,
            media_asset_id=generate_media_asset_id(),
            media_type="",
        )
        assert part.is_empty() is True


class TestTextAttachmentPartIsEmpty:
    def test_filename_normalizes_unicode_to_nfc(self) -> None:
        part = TextAttachmentPart(
            type=ContentPartType.TEXT_ATTACHMENT,
            filename="e\u0301.txt",
            text="hello",
        )

        assert part.filename == "\u00e9.txt"

    @pytest.mark.parametrize(
        "filename",
        ["", "   ", ".", "..", "dir/notes.txt", "dir\\notes.txt", "bad\nname.txt", "bad\u0085name.txt"],
    )
    def test_filename_rejects_invalid_values(self, filename: str) -> None:
        with pytest.raises(AppException) as exc_info:
            TextAttachmentPart(
                type=ContentPartType.TEXT_ATTACHMENT,
                filename=filename,
                text="hello",
            )

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    def test_filename_rejects_over_255_utf8_bytes(self) -> None:
        with pytest.raises(AppException) as exc_info:
            TypeAdapter(TextAttachmentFilename).validate_python("\u3042" * 86)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    def test_filename_rejects_non_string_values(self) -> None:
        with pytest.raises(AppException) as exc_info:
            TypeAdapter(TextAttachmentFilename).validate_python(123)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID

    def test_empty_when_text_is_blank(self) -> None:
        part = TextAttachmentPart(
            type=ContentPartType.TEXT_ATTACHMENT,
            filename="notes.txt",
            text="   ",
        )
        assert part.is_empty() is True

    def test_not_empty_when_text_has_content(self) -> None:
        part = TextAttachmentPart(
            type=ContentPartType.TEXT_ATTACHMENT,
            filename="notes.txt",
            text="hello",
        )
        assert part.is_empty() is False


class TestReasoningAndUnknownParts:
    def test_reasoning_empty_uses_trimmed_thinking(self) -> None:
        assert ReasoningPart(type=ContentPartType.REASONING, thinking="  ").is_empty() is True
        assert ReasoningPart(type=ContentPartType.REASONING, thinking="plan").is_empty() is False

    def test_unknown_part_preserves_extra_fields(self) -> None:
        part = parse_content_part({"type": "future", "payload": {"value": 1}})
        assert isinstance(part, UnknownPart)
        assert part.is_empty() is False
        dumped = part.model_dump()
        assert dumped["type"] == "future"
        assert dumped["payload"] == {"value": 1}
        assert dumped["id"] == part.id

    def test_unknown_part_preserves_supplied_id(self) -> None:
        supplied = "11111111-1111-1111-1111-111111111111"
        part = parse_content_part({"id": supplied, "type": "future", "payload": {"value": 1}})
        assert isinstance(part, UnknownPart)
        assert str(part.id) == supplied

    def test_parse_content_part_accepts_model_instance(self) -> None:
        part = ReasoningPart(type=ContentPartType.REASONING, thinking="plan")
        assert parse_content_part(part) is part


def test_semantic_content_parts_identifies_same_asset_across_part_ids_and_keeps_text_attachment_filenames() -> None:
    media_asset_id = generate_media_asset_id()
    first = ImagePart(type=ContentPartType.IMAGE, media_asset_id=media_asset_id, media_type="image/jpeg")
    rebuilt = ImagePart(type=ContentPartType.IMAGE, media_asset_id=media_asset_id, media_type="image/jpeg")
    text_with_filename = TextAttachmentPart(
        type=ContentPartType.TEXT_ATTACHMENT,
        filename="first.md",
        text="hello",
    )
    text_with_other_filename = text_with_filename.model_copy(update={"filename": "second.md"})

    assert first.id != rebuilt.id
    assert semantic_content_parts([first]) == semantic_content_parts([rebuilt])
    assert semantic_content_parts([text_with_filename]) != semantic_content_parts([text_with_other_filename])


class TestExtractSearchText:
    """extract_search_text guardrail: includes only TextPart content."""

    def test_empty_parts_returns_empty_string(self) -> None:
        assert extract_search_text([]) == ""

    def test_single_text_part_returned(self) -> None:
        parts = [TextPart(type=ContentPartType.TEXT, text="hello world")]
        assert extract_search_text(parts) == "hello world"  # pyright: ignore[reportArgumentType]  # list invariance concrete subtype list accepted

    def test_multiple_text_parts_joined_by_space(self) -> None:
        parts = [
            TextPart(type=ContentPartType.TEXT, text="part one"),
            TextPart(type=ContentPartType.TEXT, text="part two"),
        ]
        assert extract_search_text(parts) == "part one part two"  # pyright: ignore[reportArgumentType]  # list invariance concrete subtype list accepted

    def test_image_part_excluded(self) -> None:
        parts = [
            TextPart(type=ContentPartType.TEXT, text="caption"),
            ImagePart(
                type=ContentPartType.IMAGE,
                media_asset_id=generate_media_asset_id(),
                media_type="image/jpeg",
            ),
        ]
        assert extract_search_text(parts) == "caption"  # pyright: ignore[reportArgumentType]  # list invariance concrete subtype list accepted

    def test_image_only_returns_empty_string(self) -> None:
        parts = [
            ImagePart(
                type=ContentPartType.IMAGE,
                media_asset_id=generate_media_asset_id(),
                media_type="image/jpeg",
            )
        ]
        assert extract_search_text(parts) == ""  # pyright: ignore[reportArgumentType]  # list invariance concrete subtype list accepted

    def test_audio_part_excluded(self) -> None:
        parts = [
            TextPart(type=ContentPartType.TEXT, text="transcript"),
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=generate_media_asset_id(),
                media_type="audio/wav",
                format="wav",
            ),
        ]
        assert extract_search_text(parts) == "transcript"  # pyright: ignore[reportArgumentType]  # list invariance concrete subtype list accepted

    def test_document_part_excluded(self) -> None:
        parts = [
            DocumentPart(
                type=ContentPartType.DOCUMENT,
                media_asset_id=generate_media_asset_id(),
                media_type="application/pdf",
            ),
            TextPart(type=ContentPartType.TEXT, text="summary"),
        ]
        assert extract_search_text(parts) == "summary"  # pyright: ignore[reportArgumentType]  # list invariance concrete subtype list accepted


class TestPartTypeDiscriminator:
    def test_wrong_type_on_image_part_raises(self) -> None:
        with pytest.raises(AppException):
            ImagePart(
                type=ContentPartType.TEXT,
                media_asset_id=generate_media_asset_id(),  # pyright: ignore[reportArgumentType]  # intentional wrong type to test validator
                media_type="image/jpeg",
            )

    def test_wrong_type_on_input_audio_part_raises(self) -> None:
        with pytest.raises(AppException):
            InputAudioPart(
                type=ContentPartType.TEXT,
                media_asset_id=generate_media_asset_id(),  # pyright: ignore[reportArgumentType]  # intentional wrong type to test validator
                media_type="audio/wav",
                format="wav",
            )

    def test_wrong_type_on_output_audio_part_raises(self) -> None:
        with pytest.raises(AppException):
            OutputAudioPart(
                type=ContentPartType.TEXT,
                media_asset_id=generate_media_asset_id(),  # pyright: ignore[reportArgumentType]  # intentional wrong type to test validator
                media_type="audio/wav",
            )

    def test_wrong_type_on_document_part_raises(self) -> None:
        with pytest.raises(AppException):
            DocumentPart(
                type=ContentPartType.TEXT,
                media_asset_id=generate_media_asset_id(),  # pyright: ignore[reportArgumentType]  # intentional wrong type to test validator
                media_type="application/pdf",
            )

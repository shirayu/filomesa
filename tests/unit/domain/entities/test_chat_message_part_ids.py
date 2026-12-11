"""Tests for ContentPart id contract and telemetry references."""

import uuid

import pytest

from filomesa.domain.entities.chat_message import ChatMessage, _coerce_part_id
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart, UnknownPart
from filomesa.domain.value_objects.content_part_operations import normalize_part_ids, parse_content_part
from filomesa.domain.value_objects.generation_record import (
    GenerationTelemetry,
    PartTelemetry,
    PartTransitionKind,
    PartTransitionTelemetry,
)
from filomesa.domain.value_objects.message_role import MessageRole


class TestPartIdContract:
    def test_parts_get_auto_generated_ids(self) -> None:
        message = ChatMessage(
            role=MessageRole.USER,
            parts=[
                TextPart(type=ContentPartType.TEXT, text="a"),
                TextPart(type=ContentPartType.TEXT, text="b"),
            ],
        )
        ids = [part.id for part in message.parts]
        assert all(isinstance(part_id, uuid.UUID) for part_id in ids)
        assert ids[0] != ids[1]

    def test_duplicate_part_id_is_rejected(self) -> None:
        shared = uuid.uuid4()
        with pytest.raises(AppException, match="Duplicate content part id"):
            ChatMessage(
                role=MessageRole.USER,
                parts=[
                    TextPart(id=shared, type=ContentPartType.TEXT, text="a"),
                    TextPart(id=shared, type=ContentPartType.TEXT, text="b"),
                ],
            )


class TestTelemetryReferences:
    def test_valid_part_telemetry_reference(self) -> None:
        part = TextPart(type=ContentPartType.TEXT, text="answer")
        message = ChatMessage(
            role=MessageRole.ASSISTANT,
            parts=[part],
            generation_telemetry=GenerationTelemetry(
                part_telemetry={str(part.id): PartTelemetry(source="answer")},
                transition_telemetry=[
                    PartTransitionTelemetry(kind=PartTransitionKind.REASONING_TO_ANSWER, to_part_id=part.id)
                ],
            ),
        )
        assert message.generation_telemetry is not None

    def test_unknown_part_telemetry_reference_is_rejected(self) -> None:
        part = TextPart(type=ContentPartType.TEXT, text="answer")
        with pytest.raises(AppException, match="part_telemetry references an unknown part id"):
            ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[part],
                generation_telemetry=GenerationTelemetry(
                    part_telemetry={str(uuid.uuid4()): PartTelemetry(source="answer")},
                ),
            )

    def test_unknown_transition_reference_is_rejected(self) -> None:
        part = TextPart(type=ContentPartType.TEXT, text="answer")
        with pytest.raises(AppException, match="transition_telemetry references an unknown part id"):
            ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[part],
                generation_telemetry=GenerationTelemetry(
                    transition_telemetry=[
                        PartTransitionTelemetry(kind=PartTransitionKind.REASONING_TO_ANSWER, from_part_id=uuid.uuid4())
                    ],
                ),
            )


class TestNormalizePartIds:
    def test_backfill_is_deterministic_and_preserves_existing(self) -> None:
        message_id = uuid.uuid4()
        existing = str(uuid.uuid4())
        raw = [
            {"type": "text", "text": "a"},
            {"type": "reasoning", "thinking": "t", "id": existing},
            {"type": "future", "foo": 1},
        ]
        first = normalize_part_ids(raw, message_id)
        second = normalize_part_ids(raw, message_id)
        assert first == second
        assert first[1]["id"] == existing
        parsed = [parse_content_part(part) for part in first]
        assert isinstance(parsed[2], UnknownPart)
        assert isinstance(parsed[2].id, uuid.UUID)

    def test_non_dict_raw_part_is_wrapped(self) -> None:
        message_id = uuid.uuid4()

        class _FakePart:
            type = "text"

        result = normalize_part_ids([_FakePart()], message_id)
        assert len(result) == 1
        assert result[0]["type"] == "text"
        assert "id" in result[0]


class TestCoercePartId:
    def test_uuid_instance_is_returned_directly(self) -> None:
        value = uuid.uuid4()
        assert _coerce_part_id(value) == value

    def test_invalid_string_returns_none(self) -> None:
        assert _coerce_part_id("not-a-uuid") is None

    def test_none_returns_none(self) -> None:
        assert _coerce_part_id(None) is None


class TestPartTelemetryKeyCoercion:
    def test_part_telemetry_key_with_invalid_uuid_string_is_rejected(self) -> None:
        part = TextPart(type=ContentPartType.TEXT, text="hello")
        with pytest.raises(AppException, match="part_telemetry references an unknown part id"):
            ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[part],
                generation_telemetry=GenerationTelemetry(
                    part_telemetry={"not-a-valid-uuid": PartTelemetry(source="answer")},
                ),
            )

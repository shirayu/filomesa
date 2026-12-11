"""Tests for assistant continuation persistence helpers."""

from __future__ import annotations

import uuid

from filomesa.domain.value_objects.content_part import ContentPartType, ReasoningPart, TextPart
from filomesa.domain.value_objects.generation_record import (
    GenerationTelemetry,
    PartTelemetry,
    PartTransitionKind,
    PartTransitionTelemetry,
)
from filomesa.usecase.chat.continuation_persistence import build_persisted_parts_and_telemetry


def test_build_persisted_parts_without_telemetry_uses_generated_part_id() -> None:
    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        generation_telemetry=None,
    )

    assert isinstance(parts[0], TextPart)
    assert parts[0].text == "Generated answer"
    assert isinstance(parts[0].id, uuid.UUID)
    assert telemetry is None


def test_build_persisted_parts_with_reasoning_without_telemetry_uses_generated_part_id() -> None:
    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        reasoning_content="thinking",
        generation_telemetry=None,
    )

    assert [part.type for part in parts] == [ContentPartType.REASONING, ContentPartType.TEXT]
    assert isinstance(parts[0], ReasoningPart)
    assert isinstance(parts[0].id, uuid.UUID)
    assert telemetry is None


def test_build_persisted_parts_uses_single_non_answer_part_telemetry_id() -> None:
    part_id = uuid.uuid4()

    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        generation_telemetry=GenerationTelemetry(
            part_telemetry={str(part_id): PartTelemetry(source="reasoning")},
        ),
    )

    assert parts[0].id == part_id
    assert telemetry is not None
    assert telemetry.part_telemetry == {str(part_id): PartTelemetry(source="reasoning")}


def test_build_persisted_parts_uses_reasoning_transition_source_id() -> None:
    answer_part_id = uuid.uuid4()
    reasoning_part_id = uuid.uuid4()
    transition = PartTransitionTelemetry(
        from_part_id=reasoning_part_id,
        to_part_id=answer_part_id,
        kind=PartTransitionKind.REASONING_TO_ANSWER,
    )

    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        reasoning_content="thinking",
        generation_telemetry=GenerationTelemetry(
            part_telemetry={
                str(answer_part_id): PartTelemetry(source="answer"),
                str(reasoning_part_id): PartTelemetry(source="reasoning"),
            },
            transition_telemetry=[transition],
        ),
    )

    assert parts[0].id == reasoning_part_id
    assert parts[1].id == answer_part_id
    assert telemetry is not None
    assert telemetry.transition_telemetry == [transition]


def test_build_persisted_parts_uses_single_reasoning_part_telemetry_id_without_transition() -> None:
    answer_part_id = uuid.uuid4()
    reasoning_part_id = uuid.uuid4()

    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        reasoning_content="thinking",
        generation_telemetry=GenerationTelemetry(
            part_telemetry={
                str(answer_part_id): PartTelemetry(source="answer"),
                str(reasoning_part_id): PartTelemetry(source="reasoning"),
            },
        ),
    )

    assert parts[0].id == reasoning_part_id
    assert parts[1].id == answer_part_id
    assert telemetry is not None
    assert set(telemetry.part_telemetry or {}) == {str(answer_part_id), str(reasoning_part_id)}


def test_build_persisted_parts_generates_reasoning_id_when_telemetry_is_ambiguous() -> None:
    answer_part_id = uuid.uuid4()
    reasoning_part_id = uuid.uuid4()
    other_reasoning_part_id = uuid.uuid4()
    unrelated_transition = PartTransitionTelemetry(
        from_part_id=reasoning_part_id,
        to_part_id=uuid.uuid4(),
        kind=PartTransitionKind.REASONING_TO_ANSWER,
    )

    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        reasoning_content="thinking",
        generation_telemetry=GenerationTelemetry(
            part_telemetry={
                str(answer_part_id): PartTelemetry(source="answer"),
                str(reasoning_part_id): PartTelemetry(source="reasoning"),
                str(other_reasoning_part_id): PartTelemetry(source="reasoning"),
            },
            transition_telemetry=[unrelated_transition],
        ),
    )

    assert parts[0].id not in {reasoning_part_id, other_reasoning_part_id}
    assert parts[1].id == answer_part_id
    assert telemetry is not None
    assert telemetry.transition_telemetry is None


def test_build_persisted_parts_drops_invalid_part_telemetry_keys() -> None:
    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        generation_telemetry=GenerationTelemetry(
            part_telemetry={"not-a-uuid": PartTelemetry(source="answer")},
            time_to_first_token_ms=12,
        ),
    )

    assert isinstance(parts[0].id, uuid.UUID)
    assert telemetry is not None
    assert telemetry.time_to_first_token_ms == 12
    assert telemetry.part_telemetry is None


def test_build_persisted_parts_keeps_transition_without_from_part_id() -> None:
    part_id = uuid.uuid4()
    transition = PartTransitionTelemetry(
        to_part_id=part_id,
        kind=PartTransitionKind.REASONING_TO_ANSWER,
    )

    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        generation_telemetry=GenerationTelemetry(
            part_telemetry={str(part_id): PartTelemetry(source="answer")},
            transition_telemetry=[transition],
        ),
    )

    assert parts[0].id == part_id
    assert telemetry is not None
    assert telemetry.transition_telemetry == [transition]


def test_build_persisted_parts_accepts_uuid_part_telemetry_key() -> None:
    part_id = uuid.uuid4()

    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        generation_telemetry=GenerationTelemetry.model_construct(
            part_telemetry={part_id: PartTelemetry(source="answer")},
        ),
    )

    assert parts[0].id == part_id
    assert telemetry is not None
    assert telemetry.part_telemetry == {part_id: PartTelemetry(source="answer")}


def test_build_persisted_parts_skips_transition_to_unknown_part_before_answer_transition() -> None:
    answer_part_id = uuid.uuid4()
    unknown_part_id = uuid.uuid4()
    answer_transition = PartTransitionTelemetry(
        to_part_id=answer_part_id,
        kind=PartTransitionKind.REASONING_TO_ANSWER,
    )
    unknown_transition = PartTransitionTelemetry(
        to_part_id=unknown_part_id,
        kind=PartTransitionKind.REASONING_TO_ANSWER,
    )

    parts, telemetry = build_persisted_parts_and_telemetry(
        full_content="Generated answer",
        generation_telemetry=GenerationTelemetry(
            part_telemetry={str(answer_part_id): PartTelemetry(source="answer")},
            transition_telemetry=[answer_transition, unknown_transition],
        ),
    )

    assert parts[0].id == answer_part_id
    assert telemetry is not None
    assert telemetry.transition_telemetry == [answer_transition]

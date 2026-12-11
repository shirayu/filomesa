"""Persistence helpers for assistant continuation messages."""

from __future__ import annotations

import uuid

from filomesa.domain.value_objects.content_part import ContentPart, ContentPartType, ReasoningPart, TextPart
from filomesa.domain.value_objects.generation_record import GenerationTelemetry
from filomesa.domain.value_objects.identifiers import PartId

_ANSWER_PART_TELEMETRY_SOURCES = frozenset({"answer", "text", "content"})


def build_persisted_parts_and_telemetry(
    *,
    full_content: str,
    reasoning_content: str = "",
    generation_telemetry: GenerationTelemetry | None,
) -> tuple[list[ContentPart], GenerationTelemetry | None]:
    """Build saved continuation parts and telemetry with consistent part IDs."""
    answer_part_id: PartId | None = _resolve_answer_part_id(generation_telemetry)
    text_part = (
        TextPart(id=answer_part_id, type=ContentPartType.TEXT, text=full_content)
        if answer_part_id is not None
        else TextPart(type=ContentPartType.TEXT, text=full_content)
    )
    parts: list[ContentPart] = []
    if reasoning_content.strip():
        reasoning_part_id: PartId | None = _resolve_reasoning_part_id(generation_telemetry, text_part.id)
        reasoning_part = (
            ReasoningPart(id=reasoning_part_id, type=ContentPartType.REASONING, thinking=reasoning_content)
            if reasoning_part_id is not None
            else ReasoningPart(type=ContentPartType.REASONING, thinking=reasoning_content)
        )
        parts.append(reasoning_part)
    if full_content.strip() or not parts:
        parts.append(text_part)
    normalized_telemetry = _filter_telemetry_to_saved_parts(generation_telemetry, {part.id for part in parts})
    return parts, normalized_telemetry


def _resolve_answer_part_id(generation_telemetry: GenerationTelemetry | None) -> PartId | None:
    if generation_telemetry is None:
        return None

    part_telemetry = generation_telemetry.part_telemetry or {}
    transitions = generation_telemetry.transition_telemetry or []
    for transition in reversed(transitions):
        if transition.to_part_id is not None and (not part_telemetry or str(transition.to_part_id) in part_telemetry):
            return transition.to_part_id

    answer_candidates = [
        part_id
        for raw_key, telemetry in part_telemetry.items()
        if telemetry.source in _ANSWER_PART_TELEMETRY_SOURCES and (part_id := _coerce_part_id(raw_key)) is not None
    ]
    if len(answer_candidates) == 1:
        return answer_candidates[0]

    all_candidates = [part_id for raw_key in part_telemetry if (part_id := _coerce_part_id(raw_key)) is not None]
    if len(all_candidates) == 1:
        return all_candidates[0]

    return None


def _resolve_reasoning_part_id(
    generation_telemetry: GenerationTelemetry | None,
    answer_part_id: PartId,
) -> PartId | None:
    if generation_telemetry is None:
        return None

    part_telemetry = generation_telemetry.part_telemetry or {}
    transitions = generation_telemetry.transition_telemetry or []
    for transition in reversed(transitions):
        if transition.from_part_id is not None and transition.to_part_id == answer_part_id:
            return transition.from_part_id

    reasoning_candidates = [
        part_id
        for raw_key, telemetry in part_telemetry.items()
        if telemetry.source == "reasoning" and (part_id := _coerce_part_id(raw_key)) is not None
    ]
    if len(reasoning_candidates) == 1:
        return reasoning_candidates[0]
    return None


def _filter_telemetry_to_saved_parts(
    generation_telemetry: GenerationTelemetry | None,
    saved_part_ids: set[PartId],
) -> GenerationTelemetry | None:
    if generation_telemetry is None:
        return None

    part_telemetry = None
    if generation_telemetry.part_telemetry:
        part_telemetry = {
            raw_key: telemetry
            for raw_key, telemetry in generation_telemetry.part_telemetry.items()
            if _coerce_part_id(raw_key) in saved_part_ids
        }
        if not part_telemetry:
            part_telemetry = None

    transition_telemetry = None
    if generation_telemetry.transition_telemetry:
        transition_telemetry = [
            transition
            for transition in generation_telemetry.transition_telemetry
            if _transition_refs_saved_parts(transition.from_part_id, transition.to_part_id, saved_part_ids)
        ]
        if not transition_telemetry:
            transition_telemetry = None

    return generation_telemetry.model_copy(
        update={
            "part_telemetry": part_telemetry,
            "transition_telemetry": transition_telemetry,
        }
    )


def _transition_refs_saved_parts(
    from_part_id: PartId | None,
    to_part_id: PartId | None,
    saved_part_ids: set[PartId],
) -> bool:
    return all(part_id is None or part_id in saved_part_ids for part_id in (from_part_id, to_part_id))


def _coerce_part_id(value: object) -> PartId | None:
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None

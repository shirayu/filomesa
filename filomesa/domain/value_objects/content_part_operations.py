"""Operations on the ContentPart discriminated union: parsing, normalization, and derivation."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pydantic import TypeAdapter

from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DecisionInputPart,
    DecisionOutputPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.decision_search_text import decision_input_search_text, decision_output_search_text
from filomesa.domain.value_objects.identifiers import SearchIndexText, generate_deterministic_part_id

_CONTENT_PART_ADAPTER: TypeAdapter[ContentPart] = TypeAdapter(ContentPart)
_RAW_PART_ADAPTER: TypeAdapter[dict[str, Any]] = TypeAdapter(dict[str, Any])


def parse_content_part(raw: object) -> ContentPart:  # pyright: ignore[reportGeneralTypeIssues]  # Annotated union alias
    return _CONTENT_PART_ADAPTER.validate_python(raw)


def normalize_part_ids(raw_parts: list[Any], message_id: object) -> list[dict[str, Any]]:
    """Backfill stable ``id`` on raw part dicts (incl. ``UnknownPart``) before strict validation; re-runnable."""
    normalized: list[dict[str, Any]] = []
    for ordinal, raw in enumerate(raw_parts):
        if isinstance(raw, dict):
            part_dict = _RAW_PART_ADAPTER.validate_python(raw)
        else:
            part_dict = {"type": str(getattr(raw, "type", "")), "value": raw}
        if not part_dict.get("id"):
            part_dict["id"] = str(generate_deterministic_part_id(message_id, ordinal))  # pyright: ignore[reportArgumentType]  # message_id stringified inside helper
        normalized.append(part_dict)
    return normalized


def extract_search_text(parts: Sequence[ContentPart]) -> SearchIndexText:  # pyright: ignore[reportGeneralTypeIssues]  # Annotated alias
    """Extract searchable plain text from parts (text, text attachments, and the words of Decision parts).

    This is the canonical rule for DB text_content derivation (search-index only).
    Do NOT use this for message-body display — attachment text would leak into the
    rendered body. Display text must be derived from `parts` (TextPart only) instead.
    It is also NOT for provider payload serialisation — those live in infra builders.
    """
    return " ".join(text for p in parts if (text := _search_text(p)) is not None)


def _search_text(part: ContentPart) -> str | None:  # pyright: ignore[reportGeneralTypeIssues]  # Annotated alias
    if isinstance(part, TextPart | TextAttachmentPart):
        return part.text
    if isinstance(part, DecisionInputPart):
        return decision_input_search_text(part)
    if isinstance(part, DecisionOutputPart):
        return decision_output_search_text(part)
    return None


def extract_display_text(parts: Sequence[ContentPart]) -> str:  # pyright: ignore[reportGeneralTypeIssues]  # Annotated alias
    """Extract message-body display text from parts (TextPart only, excludes attachments)."""
    return " ".join(p.text for p in parts if isinstance(p, TextPart))


def extract_history_preview(parts: Sequence[ContentPart], limit: int) -> str | None:  # pyright: ignore[reportGeneralTypeIssues]  # Annotated alias
    """Return normalized TextPart-only display text bounded by code points."""
    normalized = " ".join(extract_display_text(parts).split())
    return normalized[:limit] or None


def semantic_content_parts(parts: Sequence[ContentPart]) -> list[dict[str, Any]]:  # pyright: ignore[reportGeneralTypeIssues]  # Annotated alias
    """Dump parts without their ``id`` for identity comparison across rebuilt part IDs."""
    return [part.model_dump(mode="json", exclude={"id"}) for part in parts]

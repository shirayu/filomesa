"""Persisted identity snapshot for delete-source continuation replay.

The snapshot is recorded on the continuation assistant message at the first
delete-source continuation success, while the source row still exists. It is
the backend-internal replay proof used after the source row is deleted:
replay success must compare this persisted snapshot against the existing
assistant row instead of trusting the ``deleted_source_message_id`` marker.

This is not a UI contract. It must not be exposed through public API schemas,
SSE metadata, or generated frontend artifacts.
"""

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.content_part import ContentPartType
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId
from filomesa.domain.value_objects.json_types import JsonValue
from filomesa.domain.value_objects.message_role import MessageRole

_TEXT_BEARING_PART_TYPES = (ContentPartType.TEXT.value, ContentPartType.TEXT_ATTACHMENT.value)


class SourceDeleteReplayMessageIdentity(BaseModel):
    """Identity of one side (deleted source or continuation result) of the replay proof."""

    model_config = ConfigDict(frozen=True)

    role: MessageRole
    parent_chat_message_id: MessageId | None = None
    semantic_parts: list[dict[str, JsonValue]]
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None

    def semantic_text(self) -> str:
        """Derive search-index-equivalent text from the recorded semantic parts.

        Mirrors ``extract_search_text`` over part dumps so the recorded source
        payload can be compared with a persisted message's ``text_content``.
        """
        texts: list[str] = []
        for part in self.semantic_parts:
            if part.get("type") not in _TEXT_BEARING_PART_TYPES:
                continue
            text = part.get("text")
            texts.append(text if isinstance(text, str) else "")
        return " ".join(texts)


class SourceDeleteReplayEffectiveSourceIdentity(BaseModel):
    """Request constraint that selected the source payload used for continuation."""

    model_config = ConfigDict(frozen=True)

    edited_content: str | None

    def semantic_text(self, source: SourceDeleteReplayMessageIdentity) -> str:
        """Return the exact source text used by the initial continuation mutation."""
        return self.edited_content if self.edited_content is not None else source.semantic_text()


class SourceDeleteContinuationReplaySnapshot(BaseModel):
    """Backend-internal proof tying a continuation result to its deleted source."""

    model_config = ConfigDict(frozen=True)

    source_message_id: MessageId
    source: SourceDeleteReplayMessageIdentity
    effective_source: SourceDeleteReplayEffectiveSourceIdentity
    continuation: SourceDeleteReplayMessageIdentity

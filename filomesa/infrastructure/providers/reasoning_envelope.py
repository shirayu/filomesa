"""Map provider-specific reasoning/content envelopes onto the canonical wire shape.

The adapter owns SDK and provider field names and content structures. It converts them to
provider-neutral text pieces, delegates merging to the domain, and writes the result back as
``content`` (string) and ``reasoning_content``.
"""

from enum import StrEnum
from typing import Any, TypeGuard

from openai import BaseModel as OpenAIModel
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

from filomesa.domain.services.provider_content import normalize_delta_text
from filomesa.infrastructure.logging import get_logger

logger = get_logger(__name__)


class ReasoningField(StrEnum):
    """Field names carrying reasoning text on a delta or message."""

    REASONING_CONTENT = "reasoning_content"
    REASONING = "reasoning"


class ContentChunkType(StrEnum):
    """Chunk types in a list-shaped ``content`` value."""

    TEXT = "text"
    THINKING = "thinking"


class _TypeProbe(BaseModel):
    """Reads only the declared chunk type so logs never carry chunk text."""

    type: str | None = None


class _TextType(StrEnum):
    TEXT = ContentChunkType.TEXT.value


class _ThinkingType(StrEnum):
    THINKING = ContentChunkType.THINKING.value


class _TextChunk(BaseModel):
    type: _TextType
    text: str


class _OtherChunk(BaseModel):
    """Nested chunk of a type the adapter does not read (for example a reference)."""

    model_config = ConfigDict(extra="allow")


class _ThinkingChunk(BaseModel):
    type: _ThinkingType
    thinking: list[_TextChunk | _OtherChunk]


_CHUNK_ADAPTER: TypeAdapter[_TextChunk | _ThinkingChunk] = TypeAdapter(_TextChunk | _ThinkingChunk)


def normalize_reasoning_envelope(target: OpenAIModel) -> None:
    """Rewrite ``target`` (a delta or message) in place to the canonical shape."""
    extras = target.model_extra
    if extras is None:
        extras = {}
    raw_content: object = getattr(target, "content", None)
    raw_refusal: object = getattr(target, "refusal", None)
    refusal = _as_text(raw_refusal)
    has_alias = ReasoningField.REASONING in extras
    is_list = _is_list(raw_content)
    if not has_alias and not is_list and not refusal:
        return

    answer_parts, reasoning_parts = (
        _split_content(raw_content)
        if _is_list(raw_content)
        else ([raw_content], [])
        if isinstance(raw_content, str)
        else ([], [])
    )
    result = normalize_delta_text(
        answer_parts=answer_parts,
        reasoning_parts=reasoning_parts,
        reasoning_candidates=[
            _as_text(extras.get(ReasoningField.REASONING_CONTENT)),
            _as_text(extras.get(ReasoningField.REASONING)),
        ],
        refusal=refusal,
    )
    if is_list:
        object.__setattr__(target, "content", result.content)
    elif not any(answer_parts) and result.content is not None:
        object.__setattr__(target, "content", result.content)
        target.model_fields_set.add("content")
    if refusal and any(answer_parts):
        logger.warning("Provider returned both content and refusal; preserving content")
    if has_alias:
        extras.pop(ReasoningField.REASONING, None)
    if result.reasoning is not None:
        setattr(target, ReasoningField.REASONING_CONTENT, result.reasoning)


def _is_list(value: object) -> TypeGuard[list[Any]]:
    return isinstance(value, list)


def _as_text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _split_content(raw_content: list[Any]) -> tuple[list[str], list[str]]:
    answer_parts: list[str] = []
    reasoning_parts: list[str] = []
    for item in raw_content:
        if isinstance(item, str):
            answer_parts.append(item)
            continue
        try:
            chunk = _CHUNK_ADAPTER.validate_python(item)
        except ValidationError:
            logger.warning(f"Ignoring unsupported content chunk: {_describe_chunk(item)}")
            continue
        if isinstance(chunk, _TextChunk):
            answer_parts.append(chunk.text)
        else:
            reasoning_parts.extend(piece.text for piece in chunk.thinking if isinstance(piece, _TextChunk))
    return answer_parts, reasoning_parts


def _describe_chunk(item: Any) -> str:
    try:
        return f"type={_TypeProbe.model_validate(item).type!r}"
    except ValidationError:
        return type(item).__name__

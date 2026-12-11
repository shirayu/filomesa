"""Stable model identity keys for user annotations and migration candidates."""

import hashlib
import unicodedata

from filomesa.domain.value_objects.identifiers import ModelAnnotationKey, ModelMatchKey, WireModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier

_MAX_STEM_LENGTH = 96


def _normalize_stem(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip().lower()
    normalized = normalized.replace("/", "-").replace(":", "-")
    normalized = _replace_disallowed_characters(normalized)
    normalized = _collapse_separator_runs(normalized).strip("-._")
    if not normalized or not normalized[0].isalnum():
        normalized = f"model-{normalized}" if normalized else "model"
    return normalized[:_MAX_STEM_LENGTH].rstrip("-._") or "model"


def _replace_disallowed_characters(value: str) -> str:
    """Replace each contiguous run outside the stable stem alphabet."""
    result: list[str] = []
    replacing = False
    for character in value:
        if character in "abcdefghijklmnopqrstuvwxyz0123456789._-":
            result.append(character)
            replacing = False
        elif not replacing:
            result.append("-")
            replacing = True
    return "".join(result)


def _collapse_separator_runs(value: str) -> str:
    """Collapse runs of two or more stem separators to one dash."""
    result: list[str] = []
    separators: list[str] = []
    for character in value:
        if character in "-._":
            separators.append(character)
            continue
        if separators:
            result.extend(("-",) if len(separators) >= 2 else separators)
            separators.clear()
        result.append(character)
    if separators:
        result.extend(("-",) if len(separators) >= 2 else separators)
    return "".join(result)


def build_model_annotation_key(wire_model_id: WireModelId) -> ModelAnnotationKey:
    """Build the canonical user-annotation key for a wire model identifier."""
    identifier = ModelIdentifier.parse(wire_model_id)
    stem = _normalize_stem(identifier.provider_model_id)
    digest_material = unicodedata.normalize("NFKC", identifier.provider_model_id).strip().lower()
    digest = hashlib.sha256(digest_material.encode("utf-8")).hexdigest()[:12]
    return f"mk1:{stem}:{digest}"


def build_model_match_key(wire_model_id: WireModelId) -> ModelMatchKey:
    """Build the provider-migration candidate grouping key for a wire model identifier."""
    identifier = ModelIdentifier.parse(wire_model_id)
    return f"mm1:{_normalize_stem(identifier.provider_model_id)}"


__all__ = ["build_model_annotation_key", "build_model_match_key"]

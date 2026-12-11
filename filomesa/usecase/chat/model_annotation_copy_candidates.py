"""Catalog annotation copy candidate helpers."""

from __future__ import annotations

from filomesa.domain.value_objects.identifiers import ModelMatchKey
from filomesa.domain.value_objects.model_annotation_copy import (
    ModelAnnotationMergeCandidate,
    ModelAnnotationMergeConfidence,
    ModelAnnotationMergeReason,
)
from filomesa.domain.value_objects.model_catalog import ModelCatalogItem


def build_annotation_merge_candidates(items: list[ModelCatalogItem]) -> list[ModelAnnotationMergeCandidate]:
    """Build user-confirmed annotation merge candidates from catalog items."""

    candidates = [
        _build_candidate(source, target)
        for match_items in _group_by_match_key(items).values()
        for source in _annotated_items(match_items)
        for target in _candidate_targets(source, match_items)
    ]
    return sorted(
        candidates,
        key=lambda candidate: (
            candidate.source_display_name.lower(),
            candidate.target_display_name.lower(),
            candidate.source_canonical_model_key,
            candidate.target_canonical_model_key,
        ),
    )


def _group_by_match_key(items: list[ModelCatalogItem]) -> dict[ModelMatchKey, list[ModelCatalogItem]]:
    grouped: dict[ModelMatchKey, list[ModelCatalogItem]] = {}
    for item in items:
        grouped.setdefault(item.model_match_key, []).append(item)
    return grouped


def _annotated_items(items: list[ModelCatalogItem]) -> list[ModelCatalogItem]:
    return [item for item in items if item.annotation is not None]


def _candidate_targets(source: ModelCatalogItem, items: list[ModelCatalogItem]) -> list[ModelCatalogItem]:
    return [
        item
        for item in items
        if item.canonical_model_key != source.canonical_model_key and _is_candidate_target(source, item)
    ]


def _is_candidate_target(source: ModelCatalogItem, target: ModelCatalogItem) -> bool:
    if target.annotation is None:
        return True
    if not source.available and target.available:
        return True
    return source.canonical_model_key < target.canonical_model_key


def _build_candidate(source: ModelCatalogItem, target: ModelCatalogItem) -> ModelAnnotationMergeCandidate:
    return ModelAnnotationMergeCandidate(
        source_canonical_model_key=source.canonical_model_key,
        target_canonical_model_key=target.canonical_model_key,
        source_model_match_key=source.model_match_key,
        target_model_match_key=target.model_match_key,
        source_display_name=source.display_name,
        target_display_name=target.display_name,
        reason=_candidate_reason(source, target),
        confidence=ModelAnnotationMergeConfidence.HIGH,
    )


def _candidate_reason(
    source: ModelCatalogItem,
    target: ModelCatalogItem,
) -> ModelAnnotationMergeReason:
    if not source.available and target.available:
        return ModelAnnotationMergeReason.ORPHAN_TO_AVAILABLE_SAME_MATCH_KEY
    return ModelAnnotationMergeReason.SAME_MATCH_KEY


__all__ = ["build_annotation_merge_candidates"]

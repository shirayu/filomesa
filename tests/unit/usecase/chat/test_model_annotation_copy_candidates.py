"""Tests for model annotation copy candidate helpers."""

from __future__ import annotations

from filomesa.domain.value_objects.model_annotation_copy import ModelAnnotationMergeReason
from filomesa.domain.value_objects.model_catalog import ModelCatalogItem
from filomesa.domain.value_objects.model_setting import ModelSetting
from filomesa.usecase.chat.model_annotation_copy_candidates import build_annotation_merge_candidates


def test_build_annotation_merge_candidates_prefers_orphan_source_to_available_target() -> None:
    orphan_source = ModelCatalogItem(
        canonical_model_key="mk1:shared-model:orphan000001",
        model_match_key="mm1:shared-model",
        display_name="Shared Model (old)",
        available=False,
        annotation=ModelSetting(notes="old annotation"),
    )
    available_target = ModelCatalogItem(
        canonical_model_key="mk1:shared-model:available001",
        model_match_key="mm1:shared-model",
        display_name="Shared Model",
        available=True,
        annotation=ModelSetting(notes="new annotation"),
    )

    candidates = build_annotation_merge_candidates([available_target, orphan_source])

    assert len(candidates) == 2
    orphan_to_available = next(
        candidate
        for candidate in candidates
        if candidate.source_canonical_model_key == orphan_source.canonical_model_key
    )
    assert orphan_to_available.target_canonical_model_key == available_target.canonical_model_key
    assert orphan_to_available.reason == ModelAnnotationMergeReason.ORPHAN_TO_AVAILABLE_SAME_MATCH_KEY

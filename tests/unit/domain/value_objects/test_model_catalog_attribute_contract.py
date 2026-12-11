"""Acceptance tests for model catalog attribute serialization contracts."""

from __future__ import annotations

from filomesa.domain.value_objects.model_catalog import ModelCatalogItem, ProviderAppearance


def test_provider_appearance_serializes_unknown_model_size_as_null() -> None:
    appearance = ProviderAppearance.model_validate(
        {
            "provider_id": "local",
            "wire_model_id": "local/gemma",
            "provider_local_id": "gemma",
            "model_match_key": "mm1:gemma",
            "model_family": None,
        }
    )

    assert "estimated_vram_bytes" in ProviderAppearance.model_fields
    assert "file_size_bytes" in ProviderAppearance.model_fields
    assert appearance.model_dump()["estimated_vram_bytes"] is None
    assert appearance.model_dump()["file_size_bytes"] is None


def test_model_catalog_item_serializes_aggregated_family_and_size() -> None:
    item = ModelCatalogItem.model_validate(
        {
            "canonical_model_key": "mk1:gemma:aaaaaaaaaaaa",
            "model_match_key": "mm1:gemma",
            "display_name": "gemma",
            "available": True,
            "model_family": "gemma",
            "estimated_vram_bytes": 30_064_771_072,
            "file_size_bytes": 29_293_776_896,
        }
    )

    payload = item.model_dump()
    assert payload["model_family"] == "gemma"
    assert payload["estimated_vram_bytes"] == 30_064_771_072
    assert payload["file_size_bytes"] == 29_293_776_896


def test_model_catalog_item_serializes_unknown_model_size_as_null() -> None:
    item = ModelCatalogItem.model_validate(
        {
            "canonical_model_key": "mk1:gemma:aaaaaaaaaaaa",
            "model_match_key": "mm1:gemma",
            "display_name": "gemma",
            "available": True,
        }
    )

    payload = item.model_dump()
    assert payload["model_family"] is None
    assert payload["estimated_vram_bytes"] is None
    assert payload["file_size_bytes"] is None

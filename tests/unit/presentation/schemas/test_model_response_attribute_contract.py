"""Acceptance tests for chat model response attribute serialization."""

from __future__ import annotations

from filomesa.presentation.schemas.responses.model_catalog import ModelResponse


def test_model_response_serializes_estimated_vram_bytes_and_file_size_bytes() -> None:
    response = ModelResponse.model_validate(
        {
            "id": "local/gemma",
            "object": "model",
            "created": 0,
            "owned_by": "local",
            "canonical_model_key": "mk1:gemma:aaaaaaaaaaaa",
            "model_match_key": "mm1:gemma",
            "model_family": "gemma",
            "estimated_vram_bytes": 30_064_771_072,
            "file_size_bytes": 29_293_776_896,
        }
    )

    assert "estimated_vram_bytes" in ModelResponse.model_fields
    assert "file_size_bytes" in ModelResponse.model_fields
    assert response.model_dump()["estimated_vram_bytes"] == 30_064_771_072
    assert response.model_dump()["file_size_bytes"] == 29_293_776_896


def test_model_response_serializes_unknown_model_size_as_null() -> None:
    response = ModelResponse.model_validate(
        {
            "id": "local/gemma",
            "object": "model",
            "created": 0,
            "owned_by": "local",
            "canonical_model_key": "mk1:gemma:aaaaaaaaaaaa",
            "model_match_key": "mm1:gemma",
            "model_family": None,
        }
    )

    assert response.model_dump()["estimated_vram_bytes"] is None
    assert response.model_dump()["file_size_bytes"] is None


def test_running_model_loading_entry_truncates_long_message_and_rejects_non_string() -> None:
    import pytest
    from pydantic import ValidationError

    from filomesa.presentation.schemas.responses.model_catalog import (
        MODEL_LOADING_MESSAGE_MAX_LENGTH,
        RunningModelLoadingEntry,
    )

    long_entry = RunningModelLoadingEntry(model_id="p/a", message="x" * (MODEL_LOADING_MESSAGE_MAX_LENGTH + 1))
    assert long_entry.message == "x" * MODEL_LOADING_MESSAGE_MAX_LENGTH

    with pytest.raises(ValidationError):
        RunningModelLoadingEntry.model_validate({"model_id": "p/a", "message": 123})

"""Tests for model annotation copy value objects."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.model_annotation_copy import (
    ModelAnnotationCopyRequest,
    ModelAnnotationField,
)


def test_copy_request_rejects_duplicate_targets() -> None:
    with pytest.raises(ValidationError):
        ModelAnnotationCopyRequest(
            source_canonical_model_key="mk1:source:aaaaaaaaaaaa",
            target_canonical_model_keys=["mk1:target:bbbbbbbbbbbb", "mk1:target:bbbbbbbbbbbb"],
        )


def test_copy_request_rejects_source_in_targets() -> None:
    with pytest.raises(ValidationError):
        ModelAnnotationCopyRequest(
            source_canonical_model_key="mk1:source:aaaaaaaaaaaa",
            target_canonical_model_keys=["mk1:source:aaaaaaaaaaaa"],
        )


def test_copy_request_rejects_duplicate_fields() -> None:
    with pytest.raises(ValidationError):
        ModelAnnotationCopyRequest(
            source_canonical_model_key="mk1:source:aaaaaaaaaaaa",
            target_canonical_model_keys=["mk1:target:bbbbbbbbbbbb"],
            fields=[ModelAnnotationField.ALIAS, ModelAnnotationField.ALIAS],
        )

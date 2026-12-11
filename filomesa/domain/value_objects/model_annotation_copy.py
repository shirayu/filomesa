"""Model annotation copy contracts."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.value_objects.identifiers import ModelAnnotationKey, ModelMatchKey


class ModelAnnotationMergeReason(StrEnum):
    """Reason a source annotation can be reconciled with a target model."""

    SAME_MATCH_KEY = "same_match_key"
    ORPHAN_TO_AVAILABLE_SAME_MATCH_KEY = "orphan_to_available_same_match_key"


class ModelAnnotationMergeConfidence(StrEnum):
    """Discrete confidence level for annotation reconciliation candidates."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ModelAnnotationField(StrEnum):
    """User-owned annotation fields that can be copied."""

    ALIAS = "alias"
    NOTES = "notes"
    LABEL_IDS = "label_ids"
    FAVORITE = "favorite"


class ModelAnnotationCopyConflictPolicy(StrEnum):
    """Conflict policy for copying source annotation fields to a target annotation."""

    MERGE = "merge"
    OVERWRITE = "overwrite"
    SKIP = "skip"


def default_annotation_fields() -> list[ModelAnnotationField]:
    """Return every user-owned annotation field."""

    return [
        ModelAnnotationField.ALIAS,
        ModelAnnotationField.NOTES,
        ModelAnnotationField.LABEL_IDS,
        ModelAnnotationField.FAVORITE,
    ]


class ModelAnnotationCopySourceKind(StrEnum):
    """Kind of source annotation exposed to copy workflows."""

    ACTIVE = "active"
    ISOLATED = "isolated"


class ModelAnnotationMergeCandidate(BaseModel):
    """Candidate for user-confirmed annotation reconciliation."""

    model_config = ConfigDict(frozen=True)

    source_canonical_model_key: ModelAnnotationKey
    target_canonical_model_key: ModelAnnotationKey
    source_model_match_key: ModelMatchKey
    target_model_match_key: ModelMatchKey
    source_display_name: str
    target_display_name: str
    reason: ModelAnnotationMergeReason
    confidence: ModelAnnotationMergeConfidence


class ModelAnnotationCopyRequest(BaseModel):
    """Command payload for copying an annotation to one or more models."""

    model_config = ConfigDict(extra="forbid")

    source_canonical_model_key: ModelAnnotationKey
    target_canonical_model_keys: list[ModelAnnotationKey] = Field(min_length=1, max_length=100)
    source_kind: ModelAnnotationCopySourceKind = ModelAnnotationCopySourceKind.ACTIVE
    fields: list[ModelAnnotationField] = Field(default_factory=default_annotation_fields)
    conflict_policy: ModelAnnotationCopyConflictPolicy = ModelAnnotationCopyConflictPolicy.MERGE

    @model_validator(mode="after")
    def validate_distinct_keys_and_fields(self) -> ModelAnnotationCopyRequest:
        if len(self.target_canonical_model_keys) != len(set(self.target_canonical_model_keys)):
            raise ValueError("target_canonical_model_keys must not contain duplicates")
        if self.source_canonical_model_key in self.target_canonical_model_keys:
            raise ValueError("source_canonical_model_key must not be included in target_canonical_model_keys")
        if len(self.fields) != len(set(self.fields)):
            raise ValueError("fields must not contain duplicates")
        return self


class ModelAnnotationCopyTargetResult(BaseModel):
    """Per-target result of an annotation copy command."""

    model_config = ConfigDict(frozen=True)

    target_canonical_model_key: ModelAnnotationKey
    target_annotation_fields: list[ModelAnnotationField]


class ModelAnnotationCopyResult(BaseModel):
    """Result of a manual annotation copy command."""

    model_config = ConfigDict(frozen=True)

    source_canonical_model_key: ModelAnnotationKey
    source_kind: ModelAnnotationCopySourceKind
    copied_targets: list[ModelAnnotationCopyTargetResult]


__all__ = [
    "ModelAnnotationCopyConflictPolicy",
    "ModelAnnotationCopyRequest",
    "ModelAnnotationCopyResult",
    "ModelAnnotationCopySourceKind",
    "ModelAnnotationCopyTargetResult",
    "ModelAnnotationField",
    "ModelAnnotationMergeCandidate",
    "ModelAnnotationMergeConfidence",
    "ModelAnnotationMergeReason",
    "default_annotation_fields",
]

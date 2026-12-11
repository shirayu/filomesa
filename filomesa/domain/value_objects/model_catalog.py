"""Model catalog view value objects."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.chat_params import RecommendedChatParams
from filomesa.domain.value_objects.identifiers import (
    ByteSize,
    ModelAnnotationKey,
    ModelLabelId,
    ModelMatchKey,
    ProviderId,
    ProviderModelId,
    TokenCount,
    WireModelId,
)
from filomesa.domain.value_objects.model_annotation_copy import ModelAnnotationMergeCandidate
from filomesa.domain.value_objects.model_metadata import (
    ContextWindowSource,
    InputLimitSource,
    ModelCapabilities,
)
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinition,
    ModelLabelGroupDefinition,
    ModelSetting,
)
from filomesa.domain.value_objects.provider_type import ProviderType


def _empty_provider_appearances() -> list[ProviderAppearance]:
    return []


def _empty_label_definitions() -> list[ModelLabelDefinition]:
    return []


def _empty_label_group_definitions() -> list[ModelLabelGroupDefinition]:
    return []


def _empty_label_usage_counts() -> list[ModelLabelUsageCount]:
    return []


def _empty_partial_errors() -> list[ModelCatalogPartialError]:
    return []


def _empty_merge_candidates() -> list[ModelAnnotationMergeCandidate]:
    return []


class ModelCatalogPartialError(BaseModel):
    """Recoverable provider error included in a catalog response."""

    model_config = ConfigDict(frozen=True)

    provider_id: ProviderId
    message: str


class ProviderAppearance(BaseModel):
    """One provider-local appearance of a catalog model."""

    model_config = ConfigDict(frozen=True)

    provider_id: ProviderId
    provider_name: str | None = None
    provider_type: ProviderType | None = None
    wire_model_id: WireModelId
    provider_local_id: ProviderModelId
    available: bool = True
    running: bool = False
    supports_management: bool = False
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    model_family: str | None = None
    estimated_vram_bytes: ByteSize | None = None
    file_size_bytes: ByteSize | None = None
    context_window_tokens: TokenCount | None = None
    context_window_source: ContextWindowSource | None = None
    input_limit_tokens: TokenCount | None = None
    input_limit_source: InputLimitSource | None = None
    model_match_key: ModelMatchKey
    recommended_chat_params: RecommendedChatParams | None = None


class ModelLabelUsageCount(BaseModel):
    """Usage count for a user-owned model label in the catalog."""

    model_config = ConfigDict(frozen=True)

    label_id: ModelLabelId
    count: int = Field(ge=0)


class ModelCatalogItem(BaseModel):
    """Backend-owned catalog view for model management UI."""

    model_config = ConfigDict(frozen=True)

    canonical_model_key: ModelAnnotationKey
    model_match_key: ModelMatchKey
    display_name: str
    available: bool
    provider_appearances: list[ProviderAppearance] = Field(default_factory=_empty_provider_appearances)
    capabilities: ModelCapabilities = Field(default_factory=ModelCapabilities)
    model_family: str | None = None
    estimated_vram_bytes: ByteSize | None = None
    file_size_bytes: ByteSize | None = None
    context_window_tokens: TokenCount | None = None
    context_window_source: ContextWindowSource | None = None
    input_limit_tokens: TokenCount | None = None
    input_limit_source: InputLimitSource | None = None
    annotation: ModelSetting | None = None


class ModelCatalog(BaseModel):
    """Aggregated model catalog response."""

    model_config = ConfigDict(frozen=True)

    items: list[ModelCatalogItem]
    label_definitions: list[ModelLabelDefinition] = Field(default_factory=_empty_label_definitions)
    label_group_definitions: list[ModelLabelGroupDefinition] = Field(default_factory=_empty_label_group_definitions)
    label_usage_counts: list[ModelLabelUsageCount] = Field(default_factory=_empty_label_usage_counts)
    partial_errors: list[ModelCatalogPartialError] = Field(default_factory=_empty_partial_errors)
    annotation_merge_candidates: list[ModelAnnotationMergeCandidate] = Field(default_factory=_empty_merge_candidates)


__all__ = [
    "ModelCatalog",
    "ModelCatalogItem",
    "ModelCatalogPartialError",
    "ModelLabelUsageCount",
    "ProviderAppearance",
]

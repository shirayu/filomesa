"""User-owned chat model selector view settings."""

from enum import IntEnum, StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

from filomesa.domain.value_objects.identifiers import ByteSize, ModelLabelId, ProviderId

MODEL_SIZE_RANGE_MAX_BYTES = 64 * 1024**3


class ChatModelSelectorStateVersion(IntEnum):
    """Supported persisted chat model selector state versions."""

    CURRENT = 7


class ChatModelGroupingMode(StrEnum):
    """Grouping modes for the chat model selector."""

    NONE = "none"
    PROVIDER = "provider"
    FAMILY = "family"


class ModelCapabilityFilter(StrEnum):
    """Capability filters for the chat model selector."""

    ALL = "all"
    IMAGE_INPUT = "image_input"
    IMAGE_OUTPUT = "image_output"
    AUDIO_INPUT = "audio_input"
    AUDIO_OUTPUT = "audio_output"
    REASONING_ENABLED = "reasoning_enabled"
    DECISION_OUTPUT = "decision_output"


class ModelRunningFilter(StrEnum):
    """Runtime status filters for the chat model selector."""

    ALL = "all"
    RUNNING = "running"
    STOPPED = "stopped"


class ModelFavoriteFilter(StrEnum):
    """Favorite filters for the chat model selector."""

    ALL = "all"
    FAVORITE = "favorite"


class ModelSortMode(StrEnum):
    """Sort modes for the chat model selector."""

    DEFAULT = "default"
    NAME = "name"
    PROVIDER = "provider"
    SIZE_ASC = "size_asc"
    SIZE_DESC = "size_desc"
    CONTEXT_WINDOW_ASC = "context_window_asc"
    CONTEXT_WINDOW_DESC = "context_window_desc"
    RUNNING = "running"
    FAVORITE = "favorite"


class ModelLabelFilterMode(StrEnum):
    """Label filter modes for the chat model selector."""

    ALL = "all"
    ANY = "any"
    NONE = "none"
    SPECIFIC = "specific"


class ModelSelectorFilterSortState(BaseModel):
    """Validated persisted filter and sort state for the chat model selector."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_enum_values=True)

    version: ChatModelSelectorStateVersion = ChatModelSelectorStateVersion.CURRENT
    capability_filter: ModelCapabilityFilter = ModelCapabilityFilter.ALL
    running_filter: ModelRunningFilter = ModelRunningFilter.ALL
    min_bytes: ByteSize = Field(default=0, le=MODEL_SIZE_RANGE_MAX_BYTES)
    max_bytes: ByteSize = Field(default=MODEL_SIZE_RANGE_MAX_BYTES, le=MODEL_SIZE_RANGE_MAX_BYTES)
    include_unknown_size: bool = True
    favorite_filter: ModelFavoriteFilter = ModelFavoriteFilter.ALL
    provider_id: ProviderId | None = None
    label_filter_mode: ModelLabelFilterMode = ModelLabelFilterMode.ALL
    label_id: ModelLabelId | None = None
    sort_mode: ModelSortMode = ModelSortMode.DEFAULT

    @model_validator(mode="after")
    def validate_ranges_and_label_filter(self) -> ModelSelectorFilterSortState:
        """Keep persisted ranges bounded and label mode/id semantically separate."""
        if self.min_bytes > self.max_bytes:
            raise ValueError("min_bytes must not exceed max_bytes")
        if self.label_filter_mode == ModelLabelFilterMode.SPECIFIC and self.label_id is None:
            raise ValueError("label_id is required when label_filter_mode is specific")
        if self.label_filter_mode != ModelLabelFilterMode.SPECIFIC and self.label_id is not None:
            raise ValueError("label_id must be null unless label_filter_mode is specific")
        return self


class ChatModelViewSettings(BaseModel):
    """Complete user-owned chat model selector view snapshot."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_enum_values=True)

    pin_favorite_models_first: bool = False
    grouping_mode: ChatModelGroupingMode = ChatModelGroupingMode.NONE
    filter_sort_state: ModelSelectorFilterSortState = Field(default_factory=ModelSelectorFilterSortState)

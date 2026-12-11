"""Model annotation and label value objects."""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import ModelLabelGroupId, ModelLabelId

MAX_MODEL_LABEL_IDS = 32
DEFAULT_MODEL_LABEL_GROUP_COLOR = "#64748b"


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ModelSetting(BaseModel):
    """User-owned annotation for a canonical model."""

    model_config = ConfigDict(frozen=True)

    alias: str | None = Field(default=None, max_length=120)
    notes: str = Field(default="", max_length=20_000)
    label_ids: list[ModelLabelId] = Field(default_factory=list, max_length=MAX_MODEL_LABEL_IDS)
    favorite: bool = False

    @field_validator("label_ids")
    @classmethod
    def validate_label_ids(cls, value: list[ModelLabelId]) -> list[ModelLabelId]:
        if len(value) != len(set(value)):
            raise ValueError("label_ids must not contain duplicates")
        return value


class ModelLabelGroupDefinition(BaseModel):
    """User-owned label group definition that owns label color."""

    model_config = ConfigDict(frozen=True)

    group_id: ModelLabelGroupId
    name: str = Field(min_length=1, max_length=80)
    color: str = Field(default=DEFAULT_MODEL_LABEL_GROUP_COLOR, min_length=4, max_length=7)
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str) -> str:
        if not _is_hex_color(value):
            raise ValueError("group color must be a #RGB or #RRGGBB hex color")
        return value.lower()


class ModelLabelDefinition(BaseModel):
    """User-owned label definition referenced by model annotations."""

    model_config = ConfigDict(frozen=True)

    label_id: ModelLabelId
    name: str = Field(min_length=0, max_length=80)
    group_id: ModelLabelGroupId | None = None
    icon: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=_utc_now)
    updated_at: datetime = Field(default_factory=_utc_now)

    @model_validator(mode="after")
    def validate_visible_label_content(self) -> ModelLabelDefinition:
        if not self.name.strip() and not (self.icon or "").strip():
            raise ValueError("model label name or icon is required")
        return self


class ModelSettingUpdate(BaseModel):
    """Partial update payload for a single model annotation."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    alias: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=20_000)
    label_ids: list[ModelLabelId] | None = Field(default=None, max_length=MAX_MODEL_LABEL_IDS)
    favorite: bool | None = None

    @field_validator("label_ids")
    @classmethod
    def validate_label_ids(cls, value: list[ModelLabelId] | None) -> list[ModelLabelId] | None:
        if value is not None and len(value) != len(set(value)):
            raise ValueError("label_ids must not contain duplicates")
        return value

    def to_domain(self, existing: ModelSetting | None) -> ModelSetting:
        """Apply partial changes to an existing model annotation."""
        current = existing or ModelSetting()
        update_data: dict[str, object] = {}

        if "alias" in self.model_fields_set:
            update_data["alias"] = self.alias
        if "notes" in self.model_fields_set:
            update_data["notes"] = self.notes or ""
        if "label_ids" in self.model_fields_set:
            update_data["label_ids"] = self.label_ids or []
        if "favorite" in self.model_fields_set:
            update_data["favorite"] = self.favorite if self.favorite is not None else False

        if not update_data:
            return current

        return current.model_copy(update=update_data)


class ModelLabelGroupDefinitionUpdate(BaseModel):
    """Partial update payload for one model label group definition."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    name: str | None = Field(default=None, min_length=1, max_length=80)
    color: str | None = Field(default=None, min_length=4, max_length=7)

    @field_validator("color")
    @classmethod
    def validate_color(cls, value: str | None) -> str | None:
        if value is not None and not _is_hex_color(value):
            raise ValueError("group color must be a #RGB or #RRGGBB hex color")
        return value.lower() if value is not None else value

    def to_domain(
        self,
        group_id: ModelLabelGroupId,
        existing: ModelLabelGroupDefinition | None,
    ) -> ModelLabelGroupDefinition:
        """Apply partial group definition changes."""
        current = existing or ModelLabelGroupDefinition(group_id=group_id, name=str(group_id))
        update_data: dict[str, object] = {}

        if "name" in self.model_fields_set:
            if self.name is None:
                raise AppException(ValidationErrorCode.FIELD_INVALID, "model label group name cannot be null")
            update_data["name"] = self.name
        if "color" in self.model_fields_set:
            update_data["color"] = self.color or DEFAULT_MODEL_LABEL_GROUP_COLOR

        if not update_data:
            return current

        update_data["updated_at"] = _utc_now()
        return current.model_copy(update=update_data)


class ModelLabelDefinitionUpdate(BaseModel):
    """Partial update payload for one model label definition."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    name: str | None = Field(default=None, min_length=0, max_length=80)
    group_id: ModelLabelGroupId | None = None
    icon: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=500)

    def to_domain(self, label_id: ModelLabelId, existing: ModelLabelDefinition | None) -> ModelLabelDefinition:
        """Apply partial label definition changes."""
        current = existing or ModelLabelDefinition(label_id=label_id, name=str(label_id))
        update_data: dict[str, object] = {}

        if "name" in self.model_fields_set:
            if self.name is None:
                raise AppException(ValidationErrorCode.FIELD_INVALID, "model label name cannot be null")
            update_data["name"] = self.name
        if "group_id" in self.model_fields_set:
            update_data["group_id"] = self.group_id
        if "icon" in self.model_fields_set:
            update_data["icon"] = self.icon
        if "description" in self.model_fields_set:
            update_data["description"] = self.description

        if not update_data:
            return current

        update_data["updated_at"] = _utc_now()
        return ModelLabelDefinition.model_validate(current.model_dump() | update_data)


def _is_hex_color(value: str) -> bool:
    if not value.startswith("#"):
        return False
    digits = value[1:]
    return len(digits) in {3, 6} and all(character in "0123456789abcdefABCDEF" for character in digits)


class ModelLabelMerge(BaseModel):
    """Command for merging source labels into one target label."""

    model_config = ConfigDict(extra="forbid")

    source_label_ids: list[ModelLabelId] = Field(min_length=1, max_length=MAX_MODEL_LABEL_IDS)
    target_label_id: ModelLabelId

    @model_validator(mode="after")
    def validate_distinct_labels(self) -> ModelLabelMerge:
        if len(self.source_label_ids) != len(set(self.source_label_ids)):
            raise ValueError("source_label_ids must not contain duplicates")
        if self.target_label_id in self.source_label_ids:
            raise ValueError("target_label_id must not be included in source_label_ids")
        return self

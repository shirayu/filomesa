"""Typed inventory contracts and independent source-model expectations."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path
from types import UnionType
from typing import Annotated, Any, Union, get_args, get_origin

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.media_cleanup_policy import SystemMediaCleanupPolicy
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.system_config import (
    ChatStreamingSettings,
    ExportLimitSettings,
    LiteLLMCatalogSettings,
    MediaSettings,
    SystemConfig,
)
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.presentation.schemas.requests.admin import (
    UpdateChatStreamingSettingsRequest,
    UpdateExportLimitSettingsRequest,
    UpdateLlmCatalogSettingsRequest,
    UpdateMaintenanceSettingsRequest,
    UpdateMediaCleanupPolicyRequest,
    UpdateMediaSettingsRequest,
    UpdateModelSelectorSettingsRequest,
)
from filomesa.presentation.schemas.requests.provider import CreateProviderRequest, UpdateProviderRequest
from filomesa.presentation.schemas.responses.provider import ProviderResponse

DEFAULT_INVENTORY_PATH = Path("config/settings/management_access.json")


class ConfigurationOwner(StrEnum):
    """Closed vocabulary for the model root that owns a setting."""

    BOOTSTRAP = "bootstrap"
    DATABASE = "database"
    ENVIRONMENT = "environment"
    PROVIDER = "provider"


class ConfigurationSurface(StrEnum):
    """Closed vocabulary for configuration access surfaces."""

    ADMIN_UI = "admin_ui"
    ADMIN_API = "admin_api"
    SERVER_CLI = "server_cli"
    DEPLOYMENT_CONFIG = "deployment_config"
    BOOTSTRAP_CONFIG = "bootstrap_config"
    SECRET_FILE = "secret_file"


class ConfigurationPrincipal(StrEnum):
    ADMINISTRATOR = "administrator"
    OPERATOR = "operator"
    DEPLOYMENT_OPERATOR = "deployment_operator"
    BOOTSTRAP_OPERATOR = "bootstrap_operator"


class ConfigurationAction(StrEnum):
    READ = "read"
    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class ValueExposure(StrEnum):
    VISIBLE = "visible"
    MASKED = "masked"
    HIDDEN = "hidden"
    WRITE_ONLY = "write_only"


class ApplyTiming(StrEnum):
    AFTER_SAVE = "after_save"
    NEXT_OPERATION = "next_operation"
    PROCESS_RESTART = "process_restart"
    DEPLOYMENT_CHANGE = "deployment_change"
    BOOTSTRAP_ONLY = "bootstrap_only"


class OngoingWorkEffect(StrEnum):
    UNCHANGED = "unchanged"
    SNAPSHOTTED = "snapshotted"
    INTERRUPTED = "interrupted"


class AccessEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: str = Field(min_length=1)
    symbol: str = Field(min_length=1)

    @field_validator("source")
    @classmethod
    def validate_source(cls, value: str) -> str:
        if value.startswith("/") or ".." in Path(value).parts or "\\" in value:
            raise ValueError("source must be a repository-relative path")
        return value


class ApplyRule(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    timing: ApplyTiming
    ongoing_work: OngoingWorkEffect


class ConfigurationAccess(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    surface: ConfigurationSurface
    principal: ConfigurationPrincipal
    actions: tuple[ConfigurationAction, ...] = Field(min_length=1)
    evidence: tuple[AccessEvidence, ...] = Field(min_length=1)
    apply: ApplyRule | None = None

    @model_validator(mode="after")
    def validate_actions(self) -> ConfigurationAccess:
        if len(self.actions) != len(set(self.actions)):
            raise ValueError("actions must not contain duplicates")
        if ConfigurationAction.READ in self.actions and len(self.actions) > 1:
            raise ValueError("read must be recorded separately from write actions")
        if self.apply is not None and ConfigurationAction.READ in self.actions:
            raise ValueError("read-only access cannot declare an apply rule")
        return self


class ManagementAccessEntry(BaseModel):
    """One hand-authored setting ownership and access decision."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    path: str = Field(min_length=1)
    owner: ConfigurationOwner
    access: tuple[ConfigurationAccess, ...] = Field(min_length=1)
    value_exposure: ValueExposure
    reason: str | None = None

    @field_validator("path")
    @classmethod
    def validate_path(cls, value: str) -> str:
        """Reject paths that cannot be a source-qualified inventory path."""
        if value.strip() != value or any(character.isspace() for character in value):
            raise ValueError("path must not contain leading, trailing, or internal whitespace")
        return value

    @model_validator(mode="after")
    def validate_reason(self) -> ManagementAccessEntry:
        if self.reason is not None and not self.reason.strip():
            raise ValueError("reason must not be blank")
        action_sets = [
            (access.surface, access.principal, action) for access in self.access for action in access.actions
        ]
        if len(action_sets) != len(set(action_sets)):
            raise ValueError("the same action must not be duplicated for a surface and principal")
        return self


class ManagementAccessInventory(BaseModel):
    """JSON document containing the closed management access inventory."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    settings: tuple[ManagementAccessEntry, ...] = Field(min_length=1)


def _unwrap_annotation(annotation: Any) -> Any:
    if get_origin(annotation) is Annotated:
        return get_args(annotation)[0]
    return annotation


def _nested_model(annotation: Any) -> tuple[type[BaseModel], bool] | None:
    """Return a nested model and whether it is contained in a collection."""
    annotation = _unwrap_annotation(annotation)
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation, False

    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin in (Union, UnionType):
        for candidate in args:
            if candidate is type(None):
                continue
            nested = _nested_model(candidate)
            if nested is not None:
                return nested
        return None

    if origin in (list, tuple, set, frozenset, dict):
        for candidate in args:
            nested = _nested_model(candidate)
            if nested is not None:
                return nested[0], True
    return None


def flatten_model_paths(model: type[BaseModel], prefix: str) -> tuple[str, ...]:
    """Expand model fields to source-qualified leaf paths in field order.

    Nested models are expanded recursively.  A collection containing a nested
    model inserts ``[]`` before the nested leaf fields; primitive collections
    remain a leaf at the field itself.
    """
    paths: list[str] = []
    for field_name, field in model.model_fields.items():
        field_path = f"{prefix}.{field_name}"
        nested = _nested_model(field.annotation)
        if nested is None:
            paths.append(field_path)
            continue
        nested_model, is_collection = nested
        nested_prefix = f"{field_path}[]" if is_collection else field_path
        paths.extend(flatten_model_paths(nested_model, nested_prefix))
    return tuple(paths)


_ROOT_MODELS: tuple[tuple[str, type[BaseModel], ConfigurationOwner], ...] = (
    ("system_config", SystemConfig, ConfigurationOwner.DATABASE),
    ("environment", EnvironmentSettings, ConfigurationOwner.ENVIRONMENT),
    ("bootstrap", DatabaseBootstrapSettings, ConfigurationOwner.BOOTSTRAP),
    ("provider_config[]", ProviderConfig, ConfigurationOwner.PROVIDER),
)

type WebEditableModelTarget = tuple[str, type[BaseModel], type[BaseModel]]

WEB_EDITABLE_MODEL_TARGETS: tuple[WebEditableModelTarget, ...] = (
    ("system_config.media", MediaSettings, UpdateMediaSettingsRequest),
    ("system_config.export", ExportLimitSettings, UpdateExportLimitSettingsRequest),
    (
        "system_config.media_cleanup_policy",
        SystemMediaCleanupPolicy,
        UpdateMediaCleanupPolicyRequest,
    ),
    ("system_config.model_selector", ModelSelectorSettings, UpdateModelSelectorSettingsRequest),
    ("system_config.llm_catalog", LiteLLMCatalogSettings, UpdateLlmCatalogSettingsRequest),
    ("system_config.maintenance", MaintenanceExecutionSettings, UpdateMaintenanceSettingsRequest),
    ("system_config.chat_streaming", ChatStreamingSettings, UpdateChatStreamingSettingsRequest),
)

PROVIDER_CREATE_PATHS = frozenset(flatten_model_paths(CreateProviderRequest, "provider_config[]"))
PROVIDER_UPDATE_PATHS = frozenset(flatten_model_paths(UpdateProviderRequest, "provider_config[]"))
PROVIDER_RESPONSE_PATHS = frozenset(flatten_model_paths(ProviderResponse, "provider_config[]"))
ADMIN_SETTINGS_UPDATE_PATHS = frozenset(
    path
    for prefix, _domain_model, request_model in WEB_EDITABLE_MODEL_TARGETS
    for path in flatten_model_paths(request_model, prefix)
)


def expected_setting_owners() -> dict[str, ConfigurationOwner]:
    """Build the expected source-qualified field map from the three input roots."""
    expected: dict[str, ConfigurationOwner] = {}
    for prefix, model, owner in _ROOT_MODELS:
        expected.update(dict.fromkeys(flatten_model_paths(model, prefix), owner))
    expected["provider_config[].api_key"] = ConfigurationOwner.PROVIDER
    return expected

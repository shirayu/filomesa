"""Workflow definition models and contract constants."""

from __future__ import annotations

import re
from enum import IntEnum, StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.identifiers import WorkflowEventId, WorkflowId, WorkflowPresetId
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.workflow_chat_event_payloads import (
    WorkflowUiActionPayload,
)
from filomesa.domain.value_objects.workflow_composer_visibility import (
    WorkflowComposerVisibility,
)
from filomesa.domain.value_objects.workflow_input_models import (
    WorkflowInputDefinition,
    validate_workflow_inputs,
)

type JsonLogicExpression = JsonObject | bool
WorkflowPresetVersion = Annotated[str, Field(pattern=r"^v\d{4}-\d{2}-\d{2} \d{2}:\d{2} JST$")]


class WorkflowSchemaVersion(IntEnum):
    """Supported workflow document schema versions."""

    V4 = 4


LATEST_WORKFLOW_SCHEMA_VERSION: WorkflowSchemaVersion = WorkflowSchemaVersion.V4
SUPPORTED_WORKFLOW_SCHEMA_VERSIONS = frozenset({LATEST_WORKFLOW_SCHEMA_VERSION})
TRIGGER_PATTERN = re.compile(r"^trigger\.[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")
STEP_TYPE_PATTERN = re.compile(r"^step\.[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")
DEFAULT_WORKFLOW_EXECUTION_PRIORITY = 100
WORKFLOW_REQUIRED_KEYS = ("schema_version", "id", "name", "enabled", "events")
WORKFLOW_OPTIONAL_KEYS = (
    "description",
    "execution_priority",
    "on_error",
    "inputs",
    "composer_visibility",
    "preset_origin",
)
STEP_REQUIRED_KEYS = ("type",)
STEP_OPTIONAL_KEYS = ("id", "params")
EVENT_REQUIRED_KEYS = ("id", "trigger", "steps")
EVENT_OPTIONAL_KEYS = ("enabled", "when", "on_error")
WHEN_ALLOWED_OPERATORS = ("var", "==", "!=", "<", "<=", ">", ">=", "!", "and", "or", "in")
DEFAULT_WHEN_VALIDATION_MAX_DEPTH = 8
DEFAULT_WHEN_VALIDATION_MAX_NODE_COUNT = 128
DEFAULT_WHEN_VALIDATION_MAX_LOGICAL_OPERANDS = 16


class WorkflowTriggerType(StrEnum):
    """Known workflow trigger vocabulary."""

    CHAT_BEFORE_STREAM_START = "trigger.chat.before_stream_start"
    CHAT_USER_MESSAGE_SUBMITTED = "trigger.chat.user_message_submitted"
    CHAT_STREAM_CHUNK_RECEIVED = "trigger.chat.stream_chunk_received"
    CHAT_STREAM_FINISHED = "trigger.chat.stream_finished"
    CHAT_SESSION_OPENED = "trigger.chat.session_opened"
    CHAT_WORKFLOW_UI_ACTION = "trigger.chat.workflow_ui_action"


class WorkflowStepType(StrEnum):
    """Workflow step vocabulary."""

    SET_CHAT_PARAMS = "step.set.chat_params"
    SET_CHAT_PROMPT_CONFIG = "step.set.chat_prompt_config"
    SET_SYSTEM = "step.set.system"
    SET_PROVIDER_OPTIONS = "step.set.provider_options"
    SET_TITLE_OVERRIDE = "step.set.title_override"
    APPEND_REQUEST_MESSAGE = "step.append.request_message"
    SET_REQUEST_CONTEXT = "step.set.request_context"
    CONTROL_PAUSE_GENERATION = "step.control.pause_generation"
    CONTROL_RESUME_GENERATION = "step.control.resume_generation"
    CONTROL_STOP_WORKFLOW = "step.control.stop_workflow"
    RUN_LLM_TASK = "step.run.llm_task"
    SET_VAR = "step.set.var"
    TRANSFORM_TEXT = "step.transform.text"
    TRANSFORM_TEXT_LIST = "step.transform.text_list"
    EXTRACT_JSON_PATH = "step.extract.json_path"
    GUARD_MAX_RUNS = "step.guard.max_runs"
    GUARD_COOLDOWN = "step.guard.cooldown"
    NOTIFY_USER = "step.notify.user"
    UI_SHOW_INTERACTION = "step.ui.show_interaction"
    UI_SET_COMPOSE_INPUT = "step.ui.set_compose_input"


KNOWN_TRIGGER_TYPES = frozenset(item.value for item in WorkflowTriggerType)
ALLOWED_STEP_TYPES = frozenset(item.value for item in WorkflowStepType)


_APPEND_REQUEST_MESSAGE_ALLOWED_ROLES: frozenset[str] = frozenset(
    r.value for r in MessageRole if r != MessageRole.SYSTEM
)


class StepDefinition(BaseModel):
    """Workflow step definition."""

    model_config = ConfigDict(extra="forbid")

    type: str
    id: str | None = None
    params: JsonObject = Field(default_factory=dict)

    @field_validator("type")
    @classmethod
    def validate_step_type(cls, value: str) -> str:
        """Validate step naming and allowlist membership."""
        if not STEP_TYPE_PATTERN.fullmatch(value):
            msg = "Step type must match 'step.<domain>.<action>'"
            raise ValueError(msg)
        if value not in ALLOWED_STEP_TYPES:
            msg = f"Step type is not allowed: {value}"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def validate_append_request_message_params(self) -> StepDefinition:
        """Reject role='system' for step.append.request_message.

        system messages must appear at the beginning of the message list.
        Appending a system message at the end violates most model chat-template
        constraints and causes runtime parser errors.
        """
        if self.type != WorkflowStepType.APPEND_REQUEST_MESSAGE:
            return self
        role = self.params.get("role")
        if role == MessageRole.SYSTEM:
            msg = (
                "step.append.request_message does not allow role='system'. "
                "System messages must be at the beginning of the message list; "
                "use step.set.chat_prompt_config with manual_prompt_template instead."
            )
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_show_interaction_payload(self) -> StepDefinition:
        """Restrict workflow interaction payloads to the declared contract."""
        if self.type != WorkflowStepType.UI_SHOW_INTERACTION:
            return self
        payload = self.params.get("payload")
        if payload is None:
            return self
        if not isinstance(payload, dict):
            raise ValueError("step.ui.show_interaction payload must be an object")
        WorkflowUiActionPayload.model_validate(payload)
        return self

    @model_validator(mode="after")
    def validate_set_compose_input_params(self) -> StepDefinition:
        """Validate step.ui.set_compose_input params."""
        if self.type != WorkflowStepType.UI_SET_COMPOSE_INPUT:
            return self
        text_template = self.params.get("text_template")
        if not isinstance(text_template, str) or not text_template.strip():
            raise ValueError("step.ui.set_compose_input requires non-empty 'text_template'")
        return self


class WorkflowEventDefinition(BaseModel):
    """Single event entrypoint within a workflow definition."""

    model_config = ConfigDict(extra="forbid")

    id: WorkflowEventId
    trigger: str
    steps: list[StepDefinition] = Field(min_length=1)
    enabled: bool = True
    when: JsonLogicExpression = True
    on_error: WorkflowControl | None = None

    @field_validator("trigger")
    @classmethod
    def validate_trigger(cls, value: str) -> str:
        """Validate trigger format."""
        if not TRIGGER_PATTERN.fullmatch(value):
            msg = "Trigger must match 'trigger.<domain_event>'"
            raise ValueError(msg)
        if value not in KNOWN_TRIGGER_TYPES:
            msg = f"Trigger is not allowed: {value}"
            raise ValueError(msg)
        return value


class WorkflowPresetOrigin(BaseModel):
    """Portable source attribution for a workflow imported from a preset."""

    model_config = ConfigDict(extra="forbid")

    preset_id: WorkflowPresetId
    version: WorkflowPresetVersion
    source_fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")


class WorkflowDefinition(BaseModel):
    """Workflow definition contract."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(default=LATEST_WORKFLOW_SCHEMA_VERSION, ge=1)
    id: WorkflowId
    name: str = Field(min_length=1)
    description: str | None = None
    enabled: bool
    execution_priority: int = DEFAULT_WORKFLOW_EXECUTION_PRIORITY
    events: list[WorkflowEventDefinition] = Field(min_length=1)
    inputs: dict[str, WorkflowInputDefinition] | None = None
    composer_visibility: WorkflowComposerVisibility | None = None
    preset_origin: WorkflowPresetOrigin | None = None
    on_error: WorkflowControl = WorkflowControl.CONTINUE

    @field_validator("schema_version", mode="before")
    @classmethod
    def validate_schema_version_type(cls, value: object) -> object:
        """Reject bool and non-integer schema versions."""
        if isinstance(value, bool) or not isinstance(value, int):
            msg = "schema_version must be an integer"
            raise ValueError(msg)
        if value not in SUPPORTED_WORKFLOW_SCHEMA_VERSIONS:
            msg = (
                f"Unsupported workflow schema_version={value}. "
                f"Only schema_version={LATEST_WORKFLOW_SCHEMA_VERSION.value} is supported."
            )
            raise ValueError(msg)
        return value

    @field_validator("id", mode="before")
    @classmethod
    def validate_workflow_id(cls, value: object) -> UUID:
        """Validate workflow id format (UUID v4)."""
        parsed: UUID
        if isinstance(value, UUID):
            parsed = value
        elif isinstance(value, str):
            try:
                parsed = UUID(value)
            except ValueError as exc:
                raise ValueError("Workflow id must be a UUID v4") from exc
        else:
            raise ValueError("Workflow id must be a UUID v4")
        if parsed.version != 4:
            raise ValueError("Workflow id must be a UUID v4")
        return parsed

    @field_validator("description", mode="before")
    @classmethod
    def normalize_description(cls, value: object) -> str | None:
        """Trim description and normalize blank values to None."""
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("description must be a string")
        trimmed = value.strip()
        return trimmed or None

    @model_validator(mode="after")
    def validate_event_ids_unique(self) -> WorkflowDefinition:
        """Validate event id uniqueness within workflow."""
        event_ids = [event.id for event in self.events]
        if len(event_ids) != len(set(event_ids)):
            msg = "Event id must be unique within workflow"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_step_ids_unique_across_events(self) -> WorkflowDefinition:
        """Validate step id uniqueness across all events in the workflow."""
        # lint: primitive-type-exempt - workflow-step-local identifier
        step_ids = [step.id for event in self.events for step in event.steps if step.id is not None]
        if len(step_ids) != len(set(step_ids)):
            msg = "Step id must be unique across all events in workflow"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def validate_inputs_and_template_references(self) -> WorkflowDefinition:
        """Validate input identifiers, visibility conditions, and declared template references."""
        validation_error = validate_workflow_inputs(
            self.inputs,
            (step.params for event in self.events for step in event.steps),
        )
        if validation_error is not None:
            raise ValueError(validation_error)
        return self

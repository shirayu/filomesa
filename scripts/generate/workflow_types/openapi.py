"""Build OpenAPI schema from workflow backend models."""

from __future__ import annotations

from typing import cast

from pydantic import TypeAdapter

from filomesa.domain.value_objects.workflow_chat_event_payloads import (
    SessionOpenedEventPayload,
    SessionOpenedOpenReason,
    StreamFinishedStatus,
    UserMessageSubmittedEventPayload,
    UserMessageSubmittedSourceKind,
    WorkflowUiActionEventKind,
    WorkflowUiActionEventPayload,
)
from filomesa.domain.value_objects.workflow_definition import (
    BeforeStreamStartEventPayload,
    BeforeStreamStartRequestSourceKind,
    BeforeStreamStartRequestSourceMode,
    ExecutionLogQuery,
    RuntimeBudget,
    StepError,
    StepInput,
    StepOutput,
    StepPatch,
    StreamChunkReceivedEventPayload,
    StreamFinishedEventPayload,
    WhenFieldValueType,
    WorkflowDefinition,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
    WorkflowRuntimeContext,
    WorkflowStepTrace,
    WorkflowStepTraceStatus,
    WorkflowStepType,
    WorkflowTriggerType,
)
from filomesa.domain.value_objects.workflow_interaction_models import (
    InteractionComponent,
    InteractionKind,
    InteractionVariant,
)
from filomesa.domain.value_objects.workflow_usecase_error_code import WorkflowUseCaseErrorCode
from scripts.generate.workflow_types.utils import JsonLike, replace_defs_ref

type OpenApiSchema = dict[str, JsonLike]


def build_openapi_schema() -> OpenApiSchema:
    root_schema = cast(OpenApiSchema, WorkflowDefinition.model_json_schema())

    enum_schemas: list[tuple[str, OpenApiSchema]] = [
        ("WorkflowTriggerType", cast(OpenApiSchema, TypeAdapter(WorkflowTriggerType).json_schema())),
        ("WorkflowStepType", cast(OpenApiSchema, TypeAdapter(WorkflowStepType).json_schema())),
        ("WorkflowUseCaseErrorCode", cast(OpenApiSchema, TypeAdapter(WorkflowUseCaseErrorCode).json_schema())),
        ("WorkflowStepTraceStatus", cast(OpenApiSchema, TypeAdapter(WorkflowStepTraceStatus).json_schema())),
        ("WorkflowExecutionStatus", cast(OpenApiSchema, TypeAdapter(WorkflowExecutionStatus).json_schema())),
        ("WhenFieldValueType", cast(OpenApiSchema, TypeAdapter(WhenFieldValueType).json_schema())),
        (
            "BeforeStreamStartRequestSourceKind",
            cast(OpenApiSchema, TypeAdapter(BeforeStreamStartRequestSourceKind).json_schema()),
        ),
        (
            "BeforeStreamStartRequestSourceMode",
            cast(OpenApiSchema, TypeAdapter(BeforeStreamStartRequestSourceMode).json_schema()),
        ),
        (
            "UserMessageSubmittedSourceKind",
            cast(OpenApiSchema, TypeAdapter(UserMessageSubmittedSourceKind).json_schema()),
        ),
        ("InteractionKind", cast(OpenApiSchema, TypeAdapter(InteractionKind).json_schema())),
        ("InteractionComponent", cast(OpenApiSchema, TypeAdapter(InteractionComponent).json_schema())),
        ("InteractionVariant", cast(OpenApiSchema, TypeAdapter(InteractionVariant).json_schema())),
        ("SessionOpenedOpenReason", cast(OpenApiSchema, TypeAdapter(SessionOpenedOpenReason).json_schema())),
        ("StreamFinishedStatus", cast(OpenApiSchema, TypeAdapter(StreamFinishedStatus).json_schema())),
        ("WorkflowUiActionEventKind", cast(OpenApiSchema, TypeAdapter(WorkflowUiActionEventKind).json_schema())),
    ]

    model_schemas: list[tuple[str, OpenApiSchema]] = [
        ("WorkflowRuntimeContext", cast(OpenApiSchema, WorkflowRuntimeContext.model_json_schema())),
        ("RuntimeBudget", cast(OpenApiSchema, RuntimeBudget.model_json_schema())),
        ("StepPatch", cast(OpenApiSchema, StepPatch.model_json_schema())),
        ("StepInput", cast(OpenApiSchema, StepInput.model_json_schema())),
        ("StepOutput", cast(OpenApiSchema, StepOutput.model_json_schema())),
        ("StepError", cast(OpenApiSchema, StepError.model_json_schema())),
        ("BeforeStreamStartEventPayload", cast(OpenApiSchema, BeforeStreamStartEventPayload.model_json_schema())),
        (
            "StreamChunkReceivedEventPayload",
            cast(OpenApiSchema, StreamChunkReceivedEventPayload.model_json_schema()),
        ),
        ("StreamFinishedEventPayload", cast(OpenApiSchema, StreamFinishedEventPayload.model_json_schema())),
        ("UserMessageSubmittedEventPayload", cast(OpenApiSchema, UserMessageSubmittedEventPayload.model_json_schema())),
        ("WorkflowStepTrace", cast(OpenApiSchema, WorkflowStepTrace.model_json_schema())),
        ("WorkflowExecutionRecord", cast(OpenApiSchema, WorkflowExecutionRecord.model_json_schema())),
        ("WorkflowExecutionStepRecord", cast(OpenApiSchema, WorkflowExecutionStepRecord.model_json_schema())),
        ("ExecutionLogQuery", cast(OpenApiSchema, ExecutionLogQuery.model_json_schema())),
        ("SessionOpenedEventPayload", cast(OpenApiSchema, SessionOpenedEventPayload.model_json_schema())),
        ("WorkflowUiActionEventPayload", cast(OpenApiSchema, WorkflowUiActionEventPayload.model_json_schema())),
    ]

    # Collect shared $defs starting from root schema
    shared_defs: dict[str, JsonLike] = {}
    root_defs = root_schema.pop("$defs", {})
    if isinstance(root_defs, dict):
        for raw_name, raw_schema in root_defs.items():
            shared_defs[raw_name] = replace_defs_ref(cast(JsonLike, raw_schema))

    # Register model schemas and hoist their $defs into shared_defs
    schemas: dict[str, JsonLike] = {
        "WorkflowDefinition": replace_defs_ref(root_schema),
    }
    for name, schema in enum_schemas:
        schemas[name] = replace_defs_ref(schema)
    for name, schema in model_schemas:
        defs = schema.pop("$defs", {})
        if isinstance(defs, dict):
            for raw_name, raw_schema in defs.items():
                shared_defs.setdefault(raw_name, replace_defs_ref(cast(JsonLike, raw_schema)))
        schemas[name] = replace_defs_ref(schema)

    schemas.update(shared_defs)

    return cast(
        OpenApiSchema,
        {
            "openapi": "3.1.0",
            "info": {"title": "Workflow Types Schema", "version": "1.0.0"},
            "paths": {
                "/workflow/definition": {
                    "get": {
                        "operationId": "getWorkflowDefinitionContract",
                        "responses": {
                            "200": {
                                "description": "Workflow definition contract",
                                "content": {
                                    "application/json": {"schema": {"$ref": "#/components/schemas/WorkflowDefinition"}}
                                },
                            }
                        },
                    }
                },
                "/workflow/usecase-error-code": {
                    "get": {
                        "operationId": "getWorkflowUseCaseErrorCodeContract",
                        "responses": {
                            "200": {
                                "description": "Workflow usecase error code contract",
                                "content": {
                                    "application/json": {
                                        "schema": {"$ref": "#/components/schemas/WorkflowUseCaseErrorCode"}
                                    }
                                },
                            }
                        },
                    }
                },
                "/workflow/trigger-type": {
                    "get": {
                        "operationId": "getWorkflowTriggerTypeContract",
                        "responses": {
                            "200": {
                                "description": "Workflow trigger type contract",
                                "content": {
                                    "application/json": {"schema": {"$ref": "#/components/schemas/WorkflowTriggerType"}}
                                },
                            }
                        },
                    }
                },
                "/workflow/step-type": {
                    "get": {
                        "operationId": "getWorkflowStepTypeContract",
                        "responses": {
                            "200": {
                                "description": "Workflow step type contract",
                                "content": {
                                    "application/json": {"schema": {"$ref": "#/components/schemas/WorkflowStepType"}}
                                },
                            }
                        },
                    }
                },
            },
            "components": {"schemas": schemas},
        },
    )

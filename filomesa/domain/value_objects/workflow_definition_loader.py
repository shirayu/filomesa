"""Workflow definition loader."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import TypeGuard

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import WorkflowId
from filomesa.domain.value_objects.workflow_definition_models import (
    LATEST_WORKFLOW_SCHEMA_VERSION,
    SUPPORTED_WORKFLOW_SCHEMA_VERSIONS,
    WorkflowDefinition,
)


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _has_string_keys(value: Mapping[object, object]) -> TypeGuard[Mapping[str, object]]:
    return all(isinstance(key, str) for key in value)


def load_workflow_definition(definition: object) -> WorkflowDefinition:
    """Load and validate a workflow definition."""
    if not _is_mapping(definition):
        msg = "Workflow definition must be an object"
        raise AppException(ValidationErrorCode.FIELD_INVALID, msg)

    if not _has_string_keys(definition):
        msg = "Workflow definition keys must be strings"
        raise AppException(ValidationErrorCode.FIELD_INVALID, msg)
    definition_dict = dict(definition)

    raw_schema_version = definition_dict.get("schema_version")
    if raw_schema_version is None:
        msg = "schema_version is required"
        raise AppException(ValidationErrorCode.FIELD_REQUIRED, msg)
    if isinstance(raw_schema_version, bool) or not isinstance(raw_schema_version, int):
        msg = "schema_version must be an integer"
        raise AppException(ValidationErrorCode.FIELD_INVALID, msg)

    if raw_schema_version not in SUPPORTED_WORKFLOW_SCHEMA_VERSIONS:
        msg = (
            f"Unsupported workflow schema_version={raw_schema_version}. "
            f"Only schema_version={LATEST_WORKFLOW_SCHEMA_VERSION.value} is supported."
        )
        raise AppException(ValidationErrorCode.FIELD_INVALID, msg)

    return WorkflowDefinition.model_validate(definition_dict)


def load_workflow_definitions(definitions: Sequence[object]) -> list[WorkflowDefinition]:
    """Load workflow definitions and reject duplicate workflow ids."""
    loaded_definitions: list[WorkflowDefinition] = []
    seen_ids: set[WorkflowId] = set()

    for definition in definitions:
        loaded = load_workflow_definition(definition)

        if loaded.id in seen_ids:
            msg = f"Duplicated workflow id: {loaded.id}"
            raise AppException(ValidationErrorCode.FIELD_INVALID, msg)
        seen_ids.add(loaded.id)
        loaded_definitions.append(loaded)

    return loaded_definitions

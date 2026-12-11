"""Tests for UserWorkflow entity consistency helpers."""

import uuid

import pytest

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition


def _workflow(*, workflow_id: uuid.UUID, enabled: bool) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "schema_version": 4,
            "id": str(workflow_id),
            "name": "Apply params",
            "enabled": enabled,
            "events": [
                {
                    "id": "e1",
                    "trigger": "trigger.chat.before_stream_start",
                    "steps": [{"id": "s1", "type": "step.set.var", "params": {"name": "k", "value": "v"}}],
                }
            ],
        }
    )


def test_validate_consistency_rejects_id_mismatch() -> None:
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    another_id = uuid.UUID("00000000-0000-4000-8000-000000000002")

    with pytest.raises(ValueError, match="Workflow id mismatch"):
        UserWorkflow(
            id=workflow_id,
            user_id=user_id,
            workflow=_workflow(workflow_id=another_id, enabled=True),
            enabled=True,
        )


def test_validate_consistency_rejects_enabled_mismatch() -> None:
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")

    with pytest.raises(ValueError, match="Workflow enabled mismatch"):
        UserWorkflow(
            id=workflow_id,
            user_id=user_id,
            workflow=_workflow(workflow_id=workflow_id, enabled=False),
            enabled=True,
        )


def test_set_enabled_updates_both_entity_and_payload() -> None:
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = UserWorkflow(
        id=workflow_id,
        user_id=user_id,
        workflow=_workflow(workflow_id=workflow_id, enabled=True),
        enabled=True,
    )

    result = entity.set_enabled(False)

    assert result is entity
    assert entity.enabled is False
    assert entity.workflow.enabled is False


def test_apply_workflow_replaces_entity_payload_and_duplicates() -> None:
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    next_workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000002")
    entity = UserWorkflow(
        id=workflow_id,
        user_id=user_id,
        workflow=_workflow(workflow_id=workflow_id, enabled=True),
        enabled=True,
    )

    result = entity.apply_workflow(_workflow(workflow_id=next_workflow_id, enabled=False))

    assert result is entity
    assert entity.id == next_workflow_id
    assert entity.workflow.id == next_workflow_id
    assert entity.enabled is False

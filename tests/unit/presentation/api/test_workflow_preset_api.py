"""Workflow preset API endpoint tests."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from pydantic import ValidationError

from filomesa.domain.entities.user import User
from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.domain.value_objects.workflow_preset import WorkflowPreset
from filomesa.presentation.api.workflow_preset import (
    import_workflow_preset,
    list_workflow_presets,
    update_workflow_preset,
)
from filomesa.presentation.schemas.requests.workflow import UpdateWorkflowPresetRequest
from filomesa.presentation.schemas.responses.workflow_preset import WorkflowPresetSummary
from filomesa.usecase.workflow_preset import (
    ImportWorkflowPresetUseCaseResponse,
    ListWorkflowPresetsUseCaseResponse,
    UpdateWorkflowPresetUseCaseResponse,
)


def _workflow_definition(workflow_id: uuid.UUID) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "schema_version": 4,
            "id": str(workflow_id),
            "name": "Reply suggestions",
            "description": "Show reply suggestions after response",
            "enabled": True,
            "events": [
                {
                    "id": "e1",
                    "trigger": "trigger.chat.before_stream_start",
                    "steps": [{"type": "step.set.chat_params"}],
                }
            ],
        }
    )


def _user_workflow(user_id: uuid.UUID, workflow_id: uuid.UUID) -> UserWorkflow:
    now = datetime.now(UTC)
    return UserWorkflow(
        id=workflow_id,
        user_id=user_id,
        workflow=_workflow_definition(workflow_id),
        enabled=True,
        created_at=now,
        updated_at=now,
    )


def _preset(workflow_id: uuid.UUID) -> WorkflowPreset:
    return WorkflowPreset(
        preset_id="ui/reply-suggestions",
        category="ui",
        version="v2026-11-13 00:00 JST",
        update_note="Improves suggested replies.",
        source_fingerprint="b" * 64,
        workflow=_workflow_definition(workflow_id),
    )


def test_workflow_preset_summary_rejects_invalid_version_format() -> None:
    with pytest.raises(ValidationError):
        WorkflowPresetSummary(
            preset_id="ui/reply-suggestions",
            version="2026-11-13 00:00 JST",
            update_note="Update.",
            category="ui",
            name="Reply suggestions",
            description=None,
        )


@pytest.fixture
def anonymous_user() -> User:
    return User(id=None, username="guest", email="guest@example.com", role=UserRole.USER, is_active=True)


@pytest.mark.asyncio
async def test_list_workflow_presets_success(sample_user: User) -> None:
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    preset = _preset(workflow_id)
    usecase = AsyncMock()
    usecase.execute.return_value = ListWorkflowPresetsUseCaseResponse(presets=[preset])

    response = await list_workflow_presets(current_user=sample_user, usecase=usecase)

    assert len(response.presets) == 1
    assert response.presets[0].preset_id == "ui/reply-suggestions"
    assert response.presets[0].category == "ui"
    assert response.presets[0].version == "v2026-11-13 00:00 JST"
    assert response.presets[0].update_note == "Improves suggested replies."
    assert response.presets[0].name == "Reply suggestions"
    assert response.presets[0].description == "Show reply suggestions after response"


@pytest.mark.asyncio
async def test_list_workflow_presets_empty(sample_user: User) -> None:
    usecase = AsyncMock()
    usecase.execute.return_value = ListWorkflowPresetsUseCaseResponse(presets=[])

    response = await list_workflow_presets(current_user=sample_user, usecase=usecase)

    assert response.presets == []


@pytest.mark.asyncio
async def test_import_workflow_preset_success(sample_user: User) -> None:
    assert sample_user.id is not None
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = _user_workflow(sample_user.id, workflow_id)
    usecase = AsyncMock()
    usecase.execute.return_value = ImportWorkflowPresetUseCaseResponse(workflow=entity)

    response = await import_workflow_preset(
        preset_id="ui/reply-suggestions",
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.workflow.workflow.id == workflow_id
    assert response.workflow.workflow.name == "Reply suggestions"
    usecase.execute.assert_called_once()
    call_request = usecase.execute.call_args[0][0]
    assert call_request.user_id == sample_user.id
    assert call_request.preset_id == "ui/reply-suggestions"


@pytest.mark.asyncio
async def test_import_workflow_preset_requires_user_id(anonymous_user: User) -> None:
    usecase = AsyncMock()

    with pytest.raises(AppException) as exc_info:
        await import_workflow_preset(
            preset_id="ui/reply-suggestions",
            current_user=anonymous_user,
            usecase=usecase,
        )

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
    usecase.execute.assert_not_called()


@pytest.mark.asyncio
async def test_update_workflow_preset_returns_updated_workflow(sample_user: User) -> None:
    assert sample_user.id is not None
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = _user_workflow(sample_user.id, workflow_id)
    usecase = AsyncMock()
    usecase.execute.return_value = UpdateWorkflowPresetUseCaseResponse(workflow=entity)

    response = await update_workflow_preset(
        request=UpdateWorkflowPresetRequest(
            preset_id="ui/reply-suggestions",
            workflow_id=workflow_id,
            expected_updated_at=entity.updated_at,
            confirmed_fingerprint="c" * 64,
        ),
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.workflow.workflow.id == workflow_id
    assert response.workflow.created_at == entity.created_at
    assert response.workflow.updated_at == entity.updated_at
    called_request = usecase.execute.call_args.args[0]
    assert called_request.user_id == sample_user.id
    assert called_request.preset_id == "ui/reply-suggestions"
    assert called_request.workflow_id == workflow_id
    assert called_request.confirmed_fingerprint == "c" * 64

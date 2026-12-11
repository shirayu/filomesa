"""User workflow API endpoint tests."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.user_workflow_list import InvalidUserWorkflow
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.presentation.api.user_workflow import (
    create_user_workflow,
    delete_user_workflow,
    list_user_workflows,
    set_user_workflow_enabled,
    update_user_workflow,
)
from filomesa.presentation.schemas.requests.workflow import (
    CreateUserWorkflowRequest,
    DeleteUserWorkflowRequest,
    SetUserWorkflowEnabledRequest,
    UpdateUserWorkflowRequest,
)
from filomesa.usecase.workflow import (
    CreateUserWorkflowUseCaseResponse,
    DeleteUserWorkflowUseCaseResponse,
    ListUserWorkflowsUseCaseResponse,
    SetUserWorkflowEnabledUseCaseResponse,
    UpdateUserWorkflowUseCaseResponse,
)


def _workflow(*, workflow_id: uuid.UUID, enabled: bool) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "schema_version": 4,
            "id": str(workflow_id),
            "name": "Apply params",
            "description": "Apply initial parameters before streaming",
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


def _entity(*, user_id: uuid.UUID, workflow_id: uuid.UUID, enabled: bool) -> UserWorkflow:
    now = datetime.now(UTC)
    return UserWorkflow(
        id=workflow_id,
        user_id=user_id,
        workflow=_workflow(workflow_id=workflow_id, enabled=enabled),
        enabled=enabled,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_list_user_workflows_requires_user_id() -> None:
    anonymous_user = User(id=None, username="guest", email="guest@example.com", role=UserRole.USER, is_active=True)
    usecase = AsyncMock()

    with pytest.raises(AppException) as exc_info:
        await list_user_workflows(current_user=anonymous_user, usecase=usecase)

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
    usecase.execute.assert_not_called()


@pytest.mark.asyncio
async def test_list_user_workflows_success(sample_user: User) -> None:
    assert sample_user.id is not None
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = _entity(user_id=sample_user.id, workflow_id=workflow_id, enabled=True)
    usecase = AsyncMock()
    usecase.execute.return_value = ListUserWorkflowsUseCaseResponse(
        workflows=[entity],
        invalid_workflows=[
            InvalidUserWorkflow(
                id=uuid.UUID("00000000-0000-4000-8000-0000000000ff"),
                enabled=False,
                reason="Stored workflow payload is invalid",
                raw_workflow_json="{invalid json",
            )
        ],
    )

    response = await list_user_workflows(current_user=sample_user, usecase=usecase)

    assert len(response.workflows) == 1
    assert response.workflows[0].workflow.id == workflow_id
    assert response.workflows[0].workflow.description == "Apply initial parameters before streaming"
    assert response.workflows[0].workflow.enabled is True
    assert len(response.invalid_workflows) == 1
    assert response.invalid_workflows[0].id == uuid.UUID("00000000-0000-4000-8000-0000000000ff")
    assert response.invalid_workflows[0].reason == "Stored workflow payload is invalid"
    assert response.invalid_workflows[0].raw_workflow_json == "{invalid json"


@pytest.mark.asyncio
async def test_create_user_workflow_success(sample_user: User) -> None:
    assert sample_user.id is not None
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = _entity(user_id=sample_user.id, workflow_id=workflow_id, enabled=True)
    usecase = AsyncMock()
    usecase.execute.return_value = CreateUserWorkflowUseCaseResponse(workflow=entity)

    response = await create_user_workflow(
        request=CreateUserWorkflowRequest(workflow=_workflow(workflow_id=workflow_id, enabled=True)),
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.workflow.id == workflow_id
    assert response.workflow.description == "Apply initial parameters before streaming"
    assert response.workflow.enabled is True


@pytest.mark.asyncio
async def test_update_user_workflow_rejects_path_payload_mismatch(sample_user: User) -> None:
    usecase = AsyncMock()
    path_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    payload_id = uuid.UUID("00000000-0000-4000-8000-000000000002")

    with pytest.raises(AppException) as exc_info:
        await update_user_workflow(
            workflow_id=path_id,
            request=UpdateUserWorkflowRequest(
                workflow=_workflow(workflow_id=payload_id, enabled=True), expected_updated_at=datetime.now(UTC)
            ),
            current_user=sample_user,
            usecase=usecase,
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    usecase.execute.assert_not_called()


@pytest.mark.asyncio
async def test_update_user_workflow_success(sample_user: User) -> None:
    assert sample_user.id is not None
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = _entity(user_id=sample_user.id, workflow_id=workflow_id, enabled=False)
    usecase = AsyncMock()
    usecase.execute.return_value = UpdateUserWorkflowUseCaseResponse(workflow=entity)

    response = await update_user_workflow(
        workflow_id=workflow_id,
        request=UpdateUserWorkflowRequest(
            workflow=_workflow(workflow_id=workflow_id, enabled=False), expected_updated_at=entity.updated_at
        ),
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.workflow.id == workflow_id
    assert response.workflow.description == "Apply initial parameters before streaming"
    assert response.workflow.enabled is False


@pytest.mark.asyncio
async def test_delete_user_workflow_success(sample_user: User) -> None:
    usecase = AsyncMock()
    usecase.execute.return_value = DeleteUserWorkflowUseCaseResponse(success=True)
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")

    response = await delete_user_workflow(
        workflow_id=workflow_id,
        request=DeleteUserWorkflowRequest(expected_updated_at=datetime.now(UTC)),
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.success is True


@pytest.mark.asyncio
async def test_set_user_workflow_enabled_success(sample_user: User) -> None:
    assert sample_user.id is not None
    usecase = AsyncMock()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = _entity(user_id=sample_user.id, workflow_id=workflow_id, enabled=False)
    usecase.execute.return_value = SetUserWorkflowEnabledUseCaseResponse(workflow=entity)

    response = await set_user_workflow_enabled(
        workflow_id=workflow_id,
        request=SetUserWorkflowEnabledRequest(enabled=False, expected_updated_at=entity.updated_at),
        current_user=sample_user,
        usecase=usecase,
    )

    assert response.workflow.id == workflow_id
    assert response.workflow.description == "Apply initial parameters before streaming"
    assert response.workflow.enabled is False

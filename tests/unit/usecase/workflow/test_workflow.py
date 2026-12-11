"""Tests for user workflow use cases."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_workflow_command import UserWorkflowCommandRepositoryInterface
from filomesa.domain.value_objects.user_workflow_list import InvalidUserWorkflow, UserWorkflowListResult
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.usecase.workflow import (
    CreateUserWorkflowUseCase,
    CreateUserWorkflowUseCaseRequest,
    DeleteUserWorkflowUseCase,
    DeleteUserWorkflowUseCaseRequest,
    ListUserWorkflowsUseCase,
    ListUserWorkflowsUseCaseRequest,
    SetUserWorkflowEnabledUseCase,
    SetUserWorkflowEnabledUseCaseRequest,
    UpdateUserWorkflowUseCase,
    UpdateUserWorkflowUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork

EXPECTED_REVISION = datetime(2026, 11, 13, tzinfo=UTC)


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


def _entity(
    *,
    user_id: uuid.UUID,
    workflow_id: uuid.UUID,
    enabled: bool,
    created_at: datetime | None = None,
    updated_at: datetime = EXPECTED_REVISION,
) -> UserWorkflow:
    return UserWorkflow(
        id=workflow_id,
        user_id=user_id,
        workflow=_workflow(workflow_id=workflow_id, enabled=enabled),
        enabled=enabled,
        created_at=created_at,
        updated_at=updated_at,
    )


@pytest.mark.asyncio
async def test_list_user_workflows_returns_items() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    existing = _entity(user_id=user_id, workflow_id=workflow_id, enabled=True)
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = existing

    usecase = ListUserWorkflowsUseCase(uow)
    result = await usecase.execute(ListUserWorkflowsUseCaseRequest(user_id=user_id))

    assert len(result.workflows) == 1
    assert result.workflows[0].id == workflow_id
    assert result.invalid_workflows == []


@pytest.mark.asyncio
async def test_list_user_workflows_returns_invalid_items() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-0000000000ff")

    async def list_invalid_workflows(user_id: uuid.UUID) -> UserWorkflowListResult:
        _ = user_id
        return UserWorkflowListResult(
            workflows=[],
            invalid_workflows=[
                InvalidUserWorkflow(
                    id=workflow_id,
                    enabled=False,
                    reason="Stored workflow payload is invalid",
                    raw_workflow_json="{invalid json",
                )
            ],
        )

    uow._user_workflow_query.list_by_user_id = list_invalid_workflows

    usecase = ListUserWorkflowsUseCase(uow)
    result = await usecase.execute(ListUserWorkflowsUseCaseRequest(user_id=user_id))

    assert result.workflows == []
    assert len(result.invalid_workflows) == 1
    assert result.invalid_workflows[0].id == workflow_id


@pytest.mark.asyncio
async def test_create_user_workflow_success() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    usecase = CreateUserWorkflowUseCase(uow)

    result = await usecase.execute(
        CreateUserWorkflowUseCaseRequest(
            user_id=user_id,
            workflow=_workflow(workflow_id=workflow_id, enabled=True),
        )
    )

    assert result.workflow.id == workflow_id
    assert result.workflow.user_id == user_id
    uow.assert_committed()


@pytest.mark.asyncio
async def test_create_user_workflow_duplicate_raises_validation_error() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = _entity(
        user_id=user_id,
        workflow_id=workflow_id,
        enabled=True,
    )
    usecase = CreateUserWorkflowUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            CreateUserWorkflowUseCaseRequest(
                user_id=user_id,
                workflow=_workflow(workflow_id=workflow_id, enabled=True),
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_update_user_workflow_rejects_id_mismatch() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    request_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    payload_id = uuid.UUID("00000000-0000-4000-8000-000000000002")
    usecase = UpdateUserWorkflowUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            UpdateUserWorkflowUseCaseRequest(
                user_id=user_id,
                workflow_id=request_id,
                workflow=_workflow(workflow_id=payload_id, enabled=True),
                expected_updated_at=EXPECTED_REVISION,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_update_user_workflow_not_found() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    usecase = UpdateUserWorkflowUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            UpdateUserWorkflowUseCaseRequest(
                user_id=user_id,
                workflow_id=workflow_id,
                workflow=_workflow(workflow_id=workflow_id, enabled=True),
                expected_updated_at=EXPECTED_REVISION,
            )
        )

    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_update_user_workflow_success_preserves_created_at() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    created_at = datetime.now(UTC)
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = _entity(
        user_id=user_id,
        workflow_id=workflow_id,
        enabled=True,
        created_at=created_at,
    )
    usecase = UpdateUserWorkflowUseCase(uow)

    result = await usecase.execute(
        UpdateUserWorkflowUseCaseRequest(
            user_id=user_id,
            workflow_id=workflow_id,
            workflow=_workflow(workflow_id=workflow_id, enabled=False),
            expected_updated_at=EXPECTED_REVISION,
        )
    )

    assert result.workflow.enabled is False
    assert result.workflow.workflow.enabled is False
    assert result.workflow.created_at == created_at
    uow.assert_committed()


@pytest.mark.asyncio
async def test_update_user_workflow_success_without_loading_existing_payload() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-0000000000aa")

    async def get_by_id(user_id: uuid.UUID, workflow_id: uuid.UUID) -> UserWorkflow | None:
        _ = (user_id, workflow_id)
        return _entity(user_id=user_id, workflow_id=workflow_id, enabled=True, updated_at=EXPECTED_REVISION)

    async def update(workflow: UserWorkflow, expected_updated_at: datetime) -> UserWorkflow:
        assert expected_updated_at == EXPECTED_REVISION
        return workflow.model_copy(update={"created_at": datetime.now(UTC)})

    uow._user_workflow_query.get_by_id = get_by_id
    uow._user_workflow_command.update = update
    usecase = UpdateUserWorkflowUseCase(uow)

    result = await usecase.execute(
        UpdateUserWorkflowUseCaseRequest(
            user_id=user_id,
            workflow_id=workflow_id,
            workflow=_workflow(workflow_id=workflow_id, enabled=False),
            expected_updated_at=EXPECTED_REVISION,
        )
    )

    assert result.workflow.id == workflow_id
    assert result.workflow.enabled is False
    uow.assert_committed()


@pytest.mark.asyncio
async def test_delete_user_workflow_success() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = _entity(
        user_id=user_id,
        workflow_id=workflow_id,
        enabled=True,
    )
    usecase = DeleteUserWorkflowUseCase(uow)

    result = await usecase.execute(
        DeleteUserWorkflowUseCaseRequest(
            user_id=user_id, workflow_id=workflow_id, expected_updated_at=EXPECTED_REVISION
        )
    )

    assert result.success is True
    assert (user_id, workflow_id) not in uow._user_workflow_query._workflows
    uow.assert_committed()


@pytest.mark.asyncio
async def test_delete_user_workflow_maps_missing_to_not_found() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    usecase = DeleteUserWorkflowUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            DeleteUserWorkflowUseCaseRequest(
                user_id=user_id, workflow_id=workflow_id, expected_updated_at=EXPECTED_REVISION
            )
        )

    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND


@pytest.mark.asyncio
async def test_delete_user_workflow_maps_repository_value_error_to_not_found() -> None:
    uow = StubUnitOfWork()
    uow._user_workflow_command.delete = AsyncMock(
        spec=UserWorkflowCommandRepositoryInterface.delete,
        side_effect=ValueError("missing"),
    )
    usecase = DeleteUserWorkflowUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            DeleteUserWorkflowUseCaseRequest(
                user_id=uuid.uuid4(),
                workflow_id=uuid.uuid4(),
                expected_updated_at=EXPECTED_REVISION,
            )
        )

    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND


@pytest.mark.asyncio
async def test_set_user_workflow_enabled_not_found() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    usecase = SetUserWorkflowEnabledUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(
            SetUserWorkflowEnabledUseCaseRequest(
                user_id=user_id,
                workflow_id=workflow_id,
                enabled=True,
                expected_updated_at=EXPECTED_REVISION,
            )
        )

    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND


@pytest.mark.asyncio
async def test_set_user_workflow_enabled_success() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = _entity(
        user_id=user_id,
        workflow_id=workflow_id,
        enabled=False,
    )
    usecase = SetUserWorkflowEnabledUseCase(uow)

    result = await usecase.execute(
        SetUserWorkflowEnabledUseCaseRequest(
            user_id=user_id, workflow_id=workflow_id, enabled=True, expected_updated_at=EXPECTED_REVISION
        )
    )

    assert result.workflow.enabled is True
    assert result.workflow.workflow.enabled is True
    uow.assert_committed()


@pytest.mark.asyncio
async def test_set_user_workflow_enabled_is_noop_when_value_is_unchanged() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    existing = _entity(user_id=user_id, workflow_id=workflow_id, enabled=True)
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = existing

    result = await SetUserWorkflowEnabledUseCase(uow).execute(
        SetUserWorkflowEnabledUseCaseRequest(
            user_id=user_id,
            workflow_id=workflow_id,
            enabled=True,
            expected_updated_at=EXPECTED_REVISION,
        )
    )

    assert result.workflow is existing
    uow.assert_not_committed()

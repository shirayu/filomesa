"""Tests for UserWorkflowRepositoryImpl."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.infrastructure.database import models
from filomesa.infrastructure.database.repositories.user_workflow import UserWorkflowRepositoryImpl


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


@pytest.fixture
def mock_session() -> AsyncMock:
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def repository(mock_session: AsyncMock) -> UserWorkflowRepositoryImpl:
    return UserWorkflowRepositoryImpl(mock_session)


@pytest.fixture
def sample_db_workflow() -> models.UserWorkflow:
    now = datetime.now(UTC)
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    return models.UserWorkflow(
        id=workflow_id,
        user_id=uuid.uuid4(),
        workflow_json=_workflow(workflow_id=workflow_id, enabled=True).model_dump_json(),
        enabled=True,
        created_at=now,
        updated_at=now,
    )


def test_to_entity_raises_app_exception_on_invalid_payload(
    repository: UserWorkflowRepositoryImpl, sample_db_workflow: models.UserWorkflow
) -> None:
    sample_db_workflow.workflow_json = "{invalid json"

    with pytest.raises(AppException) as exc_info:
        repository._to_entity(sample_db_workflow)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


def test_to_entity_syncs_enabled_flag_when_mismatch(
    repository: UserWorkflowRepositoryImpl, sample_db_workflow: models.UserWorkflow
) -> None:
    sample_db_workflow.enabled = False

    entity = repository._to_entity(sample_db_workflow)

    assert entity.enabled is False
    assert entity.workflow.enabled is False


def test_to_workflow_json_reflects_entity_enabled(repository: UserWorkflowRepositoryImpl) -> None:
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = repository._to_entity(
        models.UserWorkflow(
            id=workflow_id,
            user_id=uuid.uuid4(),
            workflow_json=_workflow(workflow_id=workflow_id, enabled=True).model_dump_json(),
            enabled=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
    )
    entity.enabled = False

    payload = repository._to_workflow_json(entity)
    validated = WorkflowDefinition.model_validate_json(payload)

    assert validated.enabled is False
    assert validated.description == "Apply initial parameters before streaming"


def test_to_entity_preserves_description(
    repository: UserWorkflowRepositoryImpl, sample_db_workflow: models.UserWorkflow
) -> None:
    entity = repository._to_entity(sample_db_workflow)

    assert entity.workflow.description == "Apply initial parameters before streaming"


@pytest.mark.asyncio
async def test_list_by_user_id_returns_entities(
    repository: UserWorkflowRepositoryImpl,
    mock_session: AsyncMock,
    sample_db_workflow: models.UserWorkflow,
) -> None:
    mock_result = Mock()
    mock_result.scalars.return_value.all.return_value = [sample_db_workflow]
    mock_session.execute.return_value = mock_result

    result = await repository.list_by_user_id(sample_db_workflow.user_id)

    assert len(result.workflows) == 1
    assert result.workflows[0].id == sample_db_workflow.id
    assert result.invalid_workflows == []


@pytest.mark.asyncio
async def test_list_by_user_id_returns_invalid_workflow_metadata_when_payload_is_broken(
    repository: UserWorkflowRepositoryImpl,
    mock_session: AsyncMock,
    sample_db_workflow: models.UserWorkflow,
) -> None:
    sample_db_workflow.workflow_json = "{invalid json"
    mock_result = Mock()
    mock_result.scalars.return_value.all.return_value = [sample_db_workflow]
    mock_session.execute.return_value = mock_result

    result = await repository.list_by_user_id(sample_db_workflow.user_id)

    assert result.workflows == []
    assert len(result.invalid_workflows) == 1
    assert result.invalid_workflows[0].id == sample_db_workflow.id
    assert result.invalid_workflows[0].enabled is True
    assert result.invalid_workflows[0].reason
    assert result.invalid_workflows[0].raw_workflow_json == "{invalid json"


@pytest.mark.asyncio
async def test_get_by_id_returns_none_when_missing(
    repository: UserWorkflowRepositoryImpl, mock_session: AsyncMock
) -> None:
    mock_result = Mock()
    mock_result.scalars.return_value.first.return_value = None
    mock_session.execute.return_value = mock_result

    result = await repository.get_by_id(uuid.uuid4(), uuid.uuid4())

    assert result is None


@pytest.mark.asyncio
async def test_get_by_id_returns_entity(
    repository: UserWorkflowRepositoryImpl,
    mock_session: AsyncMock,
    sample_db_workflow: models.UserWorkflow,
) -> None:
    mock_result = Mock()
    mock_result.scalars.return_value.first.return_value = sample_db_workflow
    mock_session.execute.return_value = mock_result

    result = await repository.get_by_id(sample_db_workflow.user_id, sample_db_workflow.id)

    assert result is not None
    assert result.id == sample_db_workflow.id


@pytest.mark.asyncio
async def test_exists_by_id_returns_true_when_row_exists(
    repository: UserWorkflowRepositoryImpl,
    mock_session: AsyncMock,
    sample_db_workflow: models.UserWorkflow,
) -> None:
    mock_result = Mock()
    mock_result.scalar_one_or_none.return_value = sample_db_workflow.id
    mock_session.execute.return_value = mock_result

    result = await repository.exists_by_id(sample_db_workflow.user_id, sample_db_workflow.id)

    assert result is True


@pytest.mark.asyncio
async def test_create_adds_new_model_to_session(
    repository: UserWorkflowRepositoryImpl, mock_session: AsyncMock
) -> None:
    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    user_id = uuid.uuid4()
    entity = repository._to_entity(
        models.UserWorkflow(
            id=workflow_id,
            user_id=user_id,
            workflow_json=_workflow(workflow_id=workflow_id, enabled=True).model_dump_json(),
            enabled=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
    )
    entity.created_at = None

    created = await repository.create(entity)

    mock_session.add.assert_called_once()
    added = mock_session.add.call_args.args[0]
    assert isinstance(added, models.UserWorkflow)
    assert created.id == workflow_id


@pytest.mark.asyncio
async def test_update_raises_value_error_when_missing(
    repository: UserWorkflowRepositoryImpl, mock_session: AsyncMock
) -> None:
    mock_result = Mock()
    mock_result.scalar_one_or_none.return_value = None
    mock_exists = Mock()
    mock_exists.scalar_one_or_none.return_value = None
    mock_session.execute.side_effect = [mock_result, mock_exists]

    workflow_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    entity = repository._to_entity(
        models.UserWorkflow(
            id=workflow_id,
            user_id=uuid.uuid4(),
            workflow_json=_workflow(workflow_id=workflow_id, enabled=True).model_dump_json(),
            enabled=True,
            created_at=datetime.now(UTC),
            updated_at=datetime.now(UTC),
        )
    )

    with pytest.raises(AppException) as exc_info:
        await repository.update(entity, entity.updated_at)
    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND


@pytest.mark.asyncio
async def test_update_updates_existing_model(
    repository: UserWorkflowRepositoryImpl,
    mock_session: AsyncMock,
    sample_db_workflow: models.UserWorkflow,
) -> None:
    entity = repository._to_entity(sample_db_workflow)
    expected_updated_at = entity.updated_at
    entity.set_enabled(False)
    sample_db_workflow.enabled = False
    sample_db_workflow.workflow_json = _workflow(workflow_id=sample_db_workflow.id, enabled=False).model_dump_json()
    sample_db_workflow.updated_at = expected_updated_at + timedelta(microseconds=1)
    mock_result = Mock()
    mock_result.scalar_one_or_none.return_value = sample_db_workflow
    mock_session.execute.return_value = mock_result

    updated = await repository.update(entity, expected_updated_at)

    assert updated.enabled is False
    assert updated.updated_at > expected_updated_at


@pytest.mark.asyncio
async def test_update_preserves_created_at_when_entity_has_none(
    repository: UserWorkflowRepositoryImpl,
    mock_session: AsyncMock,
    sample_db_workflow: models.UserWorkflow,
) -> None:
    entity = repository._to_entity(sample_db_workflow)
    entity.created_at = None
    update_result = Mock()
    update_result.scalar_one_or_none.return_value = sample_db_workflow
    mock_session.execute.return_value = update_result
    updated = await repository.update(entity, entity.updated_at)

    assert updated.created_at == sample_db_workflow.created_at


@pytest.mark.asyncio
async def test_delete_raises_value_error_when_missing(
    repository: UserWorkflowRepositoryImpl, mock_session: AsyncMock
) -> None:
    mock_result = Mock()
    mock_result.rowcount = 0
    mock_exists = Mock()
    mock_exists.scalar_one_or_none.return_value = None
    mock_session.execute.side_effect = [mock_result, mock_exists]

    with pytest.raises(AppException) as exc_info:
        await repository.delete(uuid.uuid4(), uuid.uuid4(), datetime.now(UTC))
    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND


@pytest.mark.asyncio
async def test_delete_removes_existing_model(
    repository: UserWorkflowRepositoryImpl,
    mock_session: AsyncMock,
    sample_db_workflow: models.UserWorkflow,
) -> None:
    mock_result = Mock()
    mock_result.rowcount = 1
    mock_session.execute.return_value = mock_result

    await repository.delete(sample_db_workflow.user_id, sample_db_workflow.id, sample_db_workflow.updated_at)

    mock_session.execute.assert_awaited_once()

"""Integration coverage for workflow revision conditional writes."""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.domain.value_objects.workflow_definition_models import WorkflowPresetOrigin
from filomesa.domain.value_objects.workflow_preset import WorkflowPreset
from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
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
from filomesa.usecase.workflow_preset import UpdateWorkflowPresetUseCase, UpdateWorkflowPresetUseCaseRequest


def _workflow(workflow_id: uuid.UUID, name: str, enabled: bool = True) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "schema_version": 4,
            "id": str(workflow_id),
            "name": name,
            "enabled": enabled,
            "events": [
                {
                    "id": "event-1",
                    "trigger": "trigger.chat.before_stream_start",
                    "steps": [{"type": "step.set.var", "params": {"name": "key", "value": name}}],
                }
            ],
        }
    )


class _PresetRepository:
    def __init__(self, preset: WorkflowPreset) -> None:
        self.preset = preset

    def list(self) -> list[WorkflowPreset]:
        return [self.preset]

    def get_by_id(self, preset_id: str) -> WorkflowPreset | None:
        return self.preset if self.preset.preset_id == preset_id else None


@pytest.mark.asyncio
async def test_stale_workflow_mutations_have_no_database_effect(integration_database_url: str) -> None:
    engine = create_async_engine(integration_database_url)
    user_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    username = f"workflow_revision_{user_id.hex[:12]}"

    def uow() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(lambda: AsyncSession(engine, expire_on_commit=False))

    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add(
                UserModel(
                    id=user_id,
                    username=username,
                    email=f"{username}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()

        created = await CreateUserWorkflowUseCase(uow()).execute(
            CreateUserWorkflowUseCaseRequest(user_id=user_id, workflow=_workflow(workflow_id, "initial"))
        )
        old_revision = created.workflow.updated_at
        assert old_revision is not None

        updated = await UpdateUserWorkflowUseCase(uow()).execute(
            UpdateUserWorkflowUseCaseRequest(
                user_id=user_id,
                workflow_id=workflow_id,
                workflow=_workflow(workflow_id, "first writer"),
                expected_updated_at=old_revision,
            )
        )
        new_revision = updated.workflow.updated_at
        assert new_revision is not None and new_revision > old_revision

        stale_requests = (
            UpdateUserWorkflowUseCase(uow()).execute(
                UpdateUserWorkflowUseCaseRequest(
                    user_id=user_id,
                    workflow_id=workflow_id,
                    workflow=_workflow(workflow_id, "stale writer"),
                    expected_updated_at=old_revision,
                )
            ),
            SetUserWorkflowEnabledUseCase(uow()).execute(
                SetUserWorkflowEnabledUseCaseRequest(
                    user_id=user_id,
                    workflow_id=workflow_id,
                    enabled=False,
                    expected_updated_at=old_revision,
                )
            ),
            DeleteUserWorkflowUseCase(uow()).execute(
                DeleteUserWorkflowUseCaseRequest(
                    user_id=user_id,
                    workflow_id=workflow_id,
                    expected_updated_at=old_revision,
                )
            ),
        )
        for operation in stale_requests:
            with pytest.raises(AppException) as exc_info:
                await operation
            assert exc_info.value.error_code == ServerErrorCode.WORKFLOW_REVISION_CONFLICT

        readback = await ListUserWorkflowsUseCase(uow()).execute(ListUserWorkflowsUseCaseRequest(user_id=user_id))
        assert len(readback.workflows) == 1
        persisted = readback.workflows[0]
        assert persisted.workflow.name == "first writer"
        assert persisted.enabled is True
        assert persisted.updated_at == new_revision

        await UpdateUserWorkflowUseCase(uow()).execute(
            UpdateUserWorkflowUseCaseRequest(
                user_id=user_id,
                workflow_id=workflow_id,
                workflow=_workflow(workflow_id, "same clock replacement"),
                expected_updated_at=new_revision,
            )
        )
        second_readback = await ListUserWorkflowsUseCase(uow()).execute(
            ListUserWorkflowsUseCaseRequest(user_id=user_id)
        )
        assert second_readback.workflows[0].updated_at > new_revision
    finally:
        async with AsyncSession(engine) as session:
            user = await session.get(UserModel, user_id)
            if user is not None:
                await session.delete(user)
            await session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_preset_update_conflict_and_confirmed_replace_read_back_from_database(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    user_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    username = f"workflow_preset_revision_{user_id.hex[:12]}"

    def uow() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(lambda: AsyncSession(engine, expire_on_commit=False))

    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add(
                UserModel(
                    id=user_id,
                    username=username,
                    email=f"{username}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()

        origin = WorkflowPresetOrigin(
            preset_id="ui/sample",
            version="v2026-11-01 00:00 JST",
            source_fingerprint="a" * 64,
        )
        installed_definition = _workflow(workflow_id, "local edit", enabled=False).model_copy(
            update={"preset_origin": origin}
        )
        created = await CreateUserWorkflowUseCase(uow()).execute(
            CreateUserWorkflowUseCaseRequest(user_id=user_id, workflow=installed_definition)
        )
        revision = created.workflow.updated_at
        assert revision is not None
        preset = WorkflowPreset(
            preset_id="ui/sample",
            category="ui",
            version="v2026-11-13 00:00 JST",
            update_note="Updated preset.",
            source_fingerprint="b" * 64,
            workflow=_workflow(uuid.uuid4(), "latest catalog content"),
        )
        usecase = UpdateWorkflowPresetUseCase(_PresetRepository(preset), uow())
        request = UpdateWorkflowPresetUseCaseRequest(
            user_id=user_id,
            preset_id=preset.preset_id,
            workflow_id=workflow_id,
            expected_updated_at=revision,
        )

        with pytest.raises(AppException) as conflict:
            await usecase.execute(request)
        assert conflict.value.error_code == ServerErrorCode.WORKFLOW_PRESET_UPDATE_CONFLICT

        after_conflict = await ListUserWorkflowsUseCase(uow()).execute(ListUserWorkflowsUseCaseRequest(user_id=user_id))
        assert after_conflict.workflows[0].workflow.name == "local edit"
        assert after_conflict.workflows[0].updated_at == revision

        updated = await usecase.execute(
            request.model_copy(update={"confirmed_fingerprint": conflict.value.context["current_fingerprint"]})
        )
        assert updated.workflow.id == workflow_id
        assert updated.workflow.enabled is False

        readback = await ListUserWorkflowsUseCase(uow()).execute(ListUserWorkflowsUseCaseRequest(user_id=user_id))
        assert len(readback.workflows) == 1
        persisted = readback.workflows[0]
        assert persisted.workflow.name == "latest catalog content"
        assert persisted.workflow.preset_origin is not None
        assert persisted.workflow.preset_origin.version == preset.version
        assert persisted.updated_at is not None and persisted.updated_at > revision
        assert persisted.enabled is False
    finally:
        async with AsyncSession(engine) as session:
            user = await session.get(UserModel, user_id)
            if user is not None:
                await session.delete(user)
            await session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_preset_update_does_not_treat_imported_defaults_as_local_edits(integration_database_url: str) -> None:
    engine = create_async_engine(integration_database_url)
    user_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    username = f"workflow_preset_clean_{user_id.hex[:12]}"

    def uow() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(lambda: AsyncSession(engine, expire_on_commit=False))

    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add(
                UserModel(
                    id=user_id,
                    username=username,
                    email=f"{username}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()

        source = _workflow(workflow_id, "source")
        source_payload = source.model_dump(mode="json", exclude={"id", "enabled", "preset_origin"}, exclude_unset=True)
        source_fingerprint = hashlib.sha256(
            json.dumps(source_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        installed_definition = source.model_copy(
            update={
                "preset_origin": WorkflowPresetOrigin(
                    preset_id="ui/sample",
                    version="v2026-11-01 00:00 JST",
                    source_fingerprint=source_fingerprint,
                )
            }
        )
        created = await CreateUserWorkflowUseCase(uow()).execute(
            CreateUserWorkflowUseCaseRequest(user_id=user_id, workflow=installed_definition)
        )
        revision = created.workflow.updated_at
        assert revision is not None
        preset = WorkflowPreset(
            preset_id="ui/sample",
            category="ui",
            version="v2026-11-13 00:00 JST",
            update_note="New catalog source.",
            source_fingerprint="c" * 64,
            workflow=_workflow(uuid.uuid4(), "new source"),
        )
        result = await UpdateWorkflowPresetUseCase(_PresetRepository(preset), uow()).execute(
            UpdateWorkflowPresetUseCaseRequest(
                user_id=user_id,
                preset_id=preset.preset_id,
                workflow_id=workflow_id,
                expected_updated_at=revision,
            )
        )

        assert result.workflow.workflow.name == "new source"
        assert result.workflow.enabled is True
        assert result.workflow.workflow.preset_origin is not None
        assert result.workflow.workflow.preset_origin.source_fingerprint == preset.source_fingerprint
    finally:
        async with AsyncSession(engine) as session:
            user = await session.get(UserModel, user_id)
            if user is not None:
                await session.delete(user)
            await session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_preset_version_only_update_advances_installed_provenance(integration_database_url: str) -> None:
    engine = create_async_engine(integration_database_url)
    user_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    username = f"workflow_preset_version_{user_id.hex[:12]}"

    def uow() -> SqlAlchemyUnitOfWork:
        return SqlAlchemyUnitOfWork(lambda: AsyncSession(engine, expire_on_commit=False))

    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add(
                UserModel(
                    id=user_id,
                    username=username,
                    email=f"{username}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()

        source = _workflow(workflow_id, "unchanged preset content")
        source_payload = source.model_dump(mode="json", exclude={"id", "enabled", "preset_origin"}, exclude_unset=True)
        source_fingerprint = hashlib.sha256(
            json.dumps(source_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        installed_definition = source.model_copy(
            update={
                "preset_origin": WorkflowPresetOrigin(
                    preset_id="ui/sample",
                    version="v2026-11-01 00:00 JST",
                    source_fingerprint=source_fingerprint,
                )
            }
        )
        created = await CreateUserWorkflowUseCase(uow()).execute(
            CreateUserWorkflowUseCaseRequest(user_id=user_id, workflow=installed_definition)
        )
        revision = created.workflow.updated_at
        assert revision is not None

        preset = WorkflowPreset(
            preset_id="ui/sample",
            category="ui",
            version="v2026-11-13 00:00 JST",
            update_note="Metadata-only release.",
            source_fingerprint=source_fingerprint,
            workflow=_workflow(uuid.uuid4(), "unchanged preset content"),
        )
        result = await UpdateWorkflowPresetUseCase(_PresetRepository(preset), uow()).execute(
            UpdateWorkflowPresetUseCaseRequest(
                user_id=user_id,
                preset_id=preset.preset_id,
                workflow_id=workflow_id,
                expected_updated_at=revision,
            )
        )

        assert result.workflow.id == workflow_id
        assert result.workflow.updated_at is not None and result.workflow.updated_at > revision
        assert result.workflow.workflow.preset_origin is not None
        assert result.workflow.workflow.preset_origin.version == preset.version

        readback = await ListUserWorkflowsUseCase(uow()).execute(ListUserWorkflowsUseCaseRequest(user_id=user_id))
        assert len(readback.workflows) == 1
        persisted = readback.workflows[0]
        assert persisted.workflow.name == "unchanged preset content"
        assert persisted.workflow.preset_origin is not None
        assert persisted.workflow.preset_origin.version == preset.version
        assert persisted.workflow.preset_origin.source_fingerprint == source_fingerprint
        assert persisted.updated_at == result.workflow.updated_at
    finally:
        async with AsyncSession(engine) as session:
            user = await session.get(UserModel, user_id)
            if user is not None:
                await session.delete(user)
            await session.commit()
        await engine.dispose()

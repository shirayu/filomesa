"""Tests for workflow preset use cases."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.domain.value_objects.workflow_definition_models import WorkflowPresetOrigin
from filomesa.domain.value_objects.workflow_preset import WorkflowPreset
from filomesa.usecase.workflow_preset import (
    ImportWorkflowPresetUseCase,
    ImportWorkflowPresetUseCaseRequest,
    ListWorkflowPresetsUseCase,
    ListWorkflowPresetsUseCaseRequest,
    UpdateWorkflowPresetUseCase,
    UpdateWorkflowPresetUseCaseRequest,
    _workflow_content_fingerprint,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _workflow(*, workflow_id: uuid.UUID) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "schema_version": 4,
            "id": str(workflow_id),
            "name": "Sample Workflow",
            "description": "A sample workflow",
            "enabled": True,
            "events": [
                {
                    "id": "e1",
                    "trigger": "trigger.chat.before_stream_start",
                    "steps": [{"id": "s1", "type": "step.set.var", "params": {"name": "k", "value": "v"}}],
                }
            ],
        }
    )


def _preset(preset_id: str = "ui/sample") -> WorkflowPreset:
    return WorkflowPreset(
        preset_id=preset_id,
        category=preset_id.split("/")[0],
        version="v2026-11-13 00:00 JST",
        update_note="Sample update.",
        source_fingerprint="a" * 64,
        workflow=_workflow(workflow_id=uuid.uuid4()),
    )


def test_existing_v4_workflow_without_preset_origin_round_trips() -> None:
    workflow = _workflow(workflow_id=uuid.uuid4())

    restored = WorkflowDefinition.model_validate_json(workflow.model_dump_json())

    assert restored.preset_origin is None


class StubWorkflowPresetRepository:
    def __init__(self, presets: list[WorkflowPreset]) -> None:
        self._presets = presets
        self._index = {p.preset_id: p for p in presets}

    def list(self) -> list[WorkflowPreset]:
        return list(self._presets)

    def get_by_id(self, preset_id: str) -> WorkflowPreset | None:
        return self._index.get(preset_id)


@pytest.mark.asyncio
async def test_list_workflow_presets_returns_all() -> None:
    repo = StubWorkflowPresetRepository([_preset("ui/a"), _preset("ui/b")])
    usecase = ListWorkflowPresetsUseCase(repo)
    result = await usecase.execute(ListWorkflowPresetsUseCaseRequest())
    assert len(result.presets) == 2
    assert {p.preset_id for p in result.presets} == {"ui/a", "ui/b"}


@pytest.mark.asyncio
async def test_list_workflow_presets_empty() -> None:
    repo = StubWorkflowPresetRepository([])
    usecase = ListWorkflowPresetsUseCase(repo)
    result = await usecase.execute(ListWorkflowPresetsUseCaseRequest())
    assert result.presets == []


@pytest.mark.asyncio
async def test_import_workflow_preset_creates_with_new_id() -> None:
    preset = _preset("ui/sample")
    original_id = preset.workflow.id
    repo = StubWorkflowPresetRepository([preset])
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()

    usecase = ImportWorkflowPresetUseCase(repo, uow)
    result = await usecase.execute(ImportWorkflowPresetUseCaseRequest(user_id=user_id, preset_id="ui/sample"))

    assert result.workflow.id != original_id
    assert result.workflow.user_id == user_id
    assert result.workflow.workflow.name == preset.workflow.name
    assert result.workflow.workflow.preset_origin is not None
    assert result.workflow.workflow.preset_origin.preset_id == "ui/sample"
    assert result.workflow.workflow.preset_origin.version == preset.version
    assert result.workflow.workflow.preset_origin.source_fingerprint == preset.source_fingerprint
    uow.assert_committed()


@pytest.mark.asyncio
async def test_import_workflow_preset_not_found_raises() -> None:
    repo = StubWorkflowPresetRepository([])
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()

    usecase = ImportWorkflowPresetUseCase(repo, uow)
    with pytest.raises(AppException) as exc_info:
        await usecase.execute(ImportWorkflowPresetUseCaseRequest(user_id=user_id, preset_id="ui/nonexistent"))
    assert exc_info.value.error_code == ServerErrorCode.NOT_FOUND


def test_import_workflow_preset_request_invalid_preset_id() -> None:
    with pytest.raises(ValidationError):
        ImportWorkflowPresetUseCaseRequest(user_id=uuid.uuid4(), preset_id="../etc/passwd")


def test_import_workflow_preset_request_two_slash_preset_id() -> None:
    with pytest.raises(ValidationError):
        ImportWorkflowPresetUseCaseRequest(user_id=uuid.uuid4(), preset_id="a/b/c")


@pytest.mark.asyncio
async def test_preset_update_requires_confirmation_for_local_edits_then_preserves_install_identity() -> None:
    user_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    revision = datetime(2026, 11, 13, tzinfo=UTC)
    preset = _preset()
    preset.source_fingerprint = "b" * 64
    local_workflow = _workflow(workflow_id=workflow_id).model_copy(
        update={
            "enabled": False,
            "preset_origin": WorkflowPresetOrigin(
                preset_id=preset.preset_id,
                version="v2026-11-01 00:00 JST",
                source_fingerprint="a" * 64,
            ),
        }
    )
    installed = UserWorkflow(
        id=workflow_id,
        user_id=user_id,
        workflow=local_workflow,
        enabled=False,
        updated_at=revision,
    )
    repo = StubWorkflowPresetRepository([preset])
    uow = StubUnitOfWork()
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = installed
    usecase = UpdateWorkflowPresetUseCase(repo, uow)
    request = UpdateWorkflowPresetUseCaseRequest(
        user_id=user_id,
        preset_id=preset.preset_id,
        workflow_id=workflow_id,
        expected_updated_at=revision,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    assert exc_info.value.error_code == ServerErrorCode.WORKFLOW_PRESET_UPDATE_CONFLICT
    current_fingerprint = exc_info.value.context["current_fingerprint"]
    assert uow._user_workflow_query._workflows[(user_id, workflow_id)] == installed

    result = await usecase.execute(request.model_copy(update={"confirmed_fingerprint": current_fingerprint}))

    assert result.workflow.id == workflow_id
    assert result.workflow.enabled is False
    assert result.workflow.workflow.preset_origin is not None
    assert result.workflow.workflow.preset_origin.version == preset.version
    assert result.workflow.workflow.preset_origin.source_fingerprint == preset.source_fingerprint
    assert result.workflow.updated_at > revision
    uow.assert_committed()


@pytest.mark.asyncio
async def test_reapplying_current_preset_is_idempotent() -> None:
    user_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    revision = datetime(2026, 11, 13, tzinfo=UTC)
    preset = _preset()
    preset.source_fingerprint = _workflow_content_fingerprint(preset.workflow)
    installed_workflow = preset.workflow.model_copy(
        update={
            "id": workflow_id,
            "enabled": False,
            "preset_origin": WorkflowPresetOrigin(
                preset_id=preset.preset_id,
                version=preset.version,
                source_fingerprint=preset.source_fingerprint,
            ),
        }
    )
    installed = UserWorkflow(
        id=workflow_id,
        user_id=user_id,
        workflow=installed_workflow,
        enabled=False,
        updated_at=revision,
    )
    uow = StubUnitOfWork()
    uow._user_workflow_query._workflows[(user_id, workflow_id)] = installed
    usecase = UpdateWorkflowPresetUseCase(StubWorkflowPresetRepository([preset]), uow)

    result = await usecase.execute(
        UpdateWorkflowPresetUseCaseRequest(
            user_id=user_id,
            preset_id=preset.preset_id,
            workflow_id=workflow_id,
            expected_updated_at=revision,
        )
    )

    assert result.workflow == installed
    uow.assert_not_committed()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "expected_code"),
    [
        ("preset_missing", ServerErrorCode.NOT_FOUND),
        ("workflow_missing", ServerErrorCode.NOT_FOUND),
        ("origin_missing", ValidationErrorCode.FIELD_INVALID),
        ("origin_mismatch", ValidationErrorCode.FIELD_INVALID),
        ("stale_revision", ServerErrorCode.WORKFLOW_REVISION_CONFLICT),
        ("unexpected_confirmation", ServerErrorCode.WORKFLOW_PRESET_UPDATE_CONFLICT),
    ],
)
async def test_update_workflow_preset_rejects_invalid_update_state(
    case: str, expected_code: ServerErrorCode | ValidationErrorCode
) -> None:
    user_id = uuid.uuid4()
    workflow_id = uuid.uuid4()
    revision = datetime(2026, 11, 13, tzinfo=UTC)
    preset = _preset()
    repo = StubWorkflowPresetRepository([] if case == "preset_missing" else [preset])
    uow = StubUnitOfWork()

    if case not in {"preset_missing", "workflow_missing"}:
        origin = None
        if case in {"origin_mismatch", "stale_revision", "unexpected_confirmation"}:
            preset.source_fingerprint = _workflow_content_fingerprint(preset.workflow)
            origin = WorkflowPresetOrigin(
                preset_id="ui/another" if case == "origin_mismatch" else preset.preset_id,
                version=preset.version,
                source_fingerprint=preset.source_fingerprint,
            )
        installed = UserWorkflow(
            id=workflow_id,
            user_id=user_id,
            workflow=_workflow(workflow_id=workflow_id).model_copy(update={"preset_origin": origin}),
            enabled=True,
            updated_at=revision,
        )
        uow._user_workflow_query._workflows[(user_id, workflow_id)] = installed

    request = UpdateWorkflowPresetUseCaseRequest(
        user_id=user_id,
        preset_id=preset.preset_id,
        workflow_id=workflow_id,
        expected_updated_at=revision + datetime.resolution if case == "stale_revision" else revision,
        confirmed_fingerprint="f" * 64 if case == "unexpected_confirmation" else None,
    )

    with pytest.raises(AppException) as exc_info:
        await UpdateWorkflowPresetUseCase(repo, uow).execute(request)

    assert exc_info.value.error_code == expected_code

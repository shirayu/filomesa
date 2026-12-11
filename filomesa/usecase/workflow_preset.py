"""Workflow preset use cases."""

import hashlib
import json
import logging
from datetime import datetime

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.workflow_preset_repository import WorkflowPresetRepositoryInterface
from filomesa.domain.value_objects.identifiers import UserId, WorkflowId, generate_workflow_id
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.domain.value_objects.workflow_definition_models import WorkflowPresetOrigin
from filomesa.domain.value_objects.workflow_preset import WorkflowPreset, WorkflowPresetId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

logger = logging.getLogger(__name__)


class ListWorkflowPresetsUseCaseRequest(UseCaseRequest):
    """List workflow presets request."""


class ListWorkflowPresetsUseCaseResponse(UseCaseResponse):
    """List workflow presets response."""

    presets: list[WorkflowPreset]


class ListWorkflowPresetsUseCase(BaseUseCase[ListWorkflowPresetsUseCaseRequest, ListWorkflowPresetsUseCaseResponse]):
    def __init__(self, repo: WorkflowPresetRepositoryInterface) -> None:
        self._repo = repo

    async def execute(self, request: ListWorkflowPresetsUseCaseRequest) -> ListWorkflowPresetsUseCaseResponse:
        return ListWorkflowPresetsUseCaseResponse(presets=self._repo.list())


class ImportWorkflowPresetUseCaseRequest(UseCaseRequest):
    """Import workflow preset request."""

    user_id: UserId
    preset_id: WorkflowPresetId


class ImportWorkflowPresetUseCaseResponse(UseCaseResponse):
    """Import workflow preset response."""

    workflow: UserWorkflow


class ImportWorkflowPresetUseCase(BaseUseCase[ImportWorkflowPresetUseCaseRequest, ImportWorkflowPresetUseCaseResponse]):
    def __init__(self, repo: WorkflowPresetRepositoryInterface, uow: UnitOfWorkInterface) -> None:
        self._repo = repo
        self._uow = uow

    async def execute(self, request: ImportWorkflowPresetUseCaseRequest) -> ImportWorkflowPresetUseCaseResponse:
        preset = self._repo.get_by_id(request.preset_id)
        if preset is None:
            raise AppException(ServerErrorCode.NOT_FOUND, "Workflow preset not found")

        new_workflow = preset.workflow.model_copy(
            update={
                "id": generate_workflow_id(),
                "preset_origin": WorkflowPresetOrigin(
                    preset_id=preset.preset_id,
                    version=preset.version,
                    source_fingerprint=preset.source_fingerprint,
                ),
            }
        )

        async with self._uow:
            entity = UserWorkflow(
                id=new_workflow.id,
                user_id=request.user_id,
                workflow=new_workflow,
                enabled=new_workflow.enabled,
            )
            created = await self._uow.user_workflow_command.create(entity)
            await self._uow.commit()
            logger.info(
                "audit: workflow imported from preset",
                extra={
                    "preset_id": request.preset_id,
                    "workflow_id": str(new_workflow.id),
                    "user_id": str(request.user_id),
                },
            )
        return ImportWorkflowPresetUseCaseResponse(workflow=created)


class UpdateWorkflowPresetUseCaseRequest(UseCaseRequest):
    """Update one installed preset workflow at a known revision."""

    user_id: UserId
    preset_id: WorkflowPresetId
    workflow_id: WorkflowId
    expected_updated_at: datetime
    confirmed_fingerprint: str | None = None


class UpdateWorkflowPresetUseCaseResponse(UseCaseResponse):
    workflow: UserWorkflow


def _workflow_content_fingerprint(workflow: WorkflowDefinition) -> str:
    payload = workflow.model_dump(mode="json", exclude={"id", "enabled", "preset_origin"}, exclude_unset=True)
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class UpdateWorkflowPresetUseCase(BaseUseCase[UpdateWorkflowPresetUseCaseRequest, UpdateWorkflowPresetUseCaseResponse]):
    """Safely apply a catalog preset update to one existing installation."""

    def __init__(self, repo: WorkflowPresetRepositoryInterface, uow: UnitOfWorkInterface) -> None:
        self._repo = repo
        self._uow = uow

    async def execute(self, request: UpdateWorkflowPresetUseCaseRequest) -> UpdateWorkflowPresetUseCaseResponse:
        preset = self._repo.get_by_id(request.preset_id)
        if preset is None:
            raise AppException(ServerErrorCode.NOT_FOUND, "Workflow preset not found")

        async with self._uow:
            installed = await self._uow.user_workflow_query.get_by_id(request.user_id, request.workflow_id)
            if installed is None:
                raise AppException(ServerErrorCode.NOT_FOUND, "Installed workflow not found")
            origin = installed.workflow.preset_origin
            if origin is None or origin.preset_id != request.preset_id:
                raise AppException(ValidationErrorCode.FIELD_INVALID, "Workflow is not installed from this preset")
            if installed.updated_at != request.expected_updated_at:
                raise AppException(ServerErrorCode.WORKFLOW_REVISION_CONFLICT, "Workflow revision is stale")

            current_fingerprint = _workflow_content_fingerprint(installed.workflow)
            if current_fingerprint != origin.source_fingerprint:
                if request.confirmed_fingerprint != current_fingerprint:
                    raise AppException(
                        ServerErrorCode.WORKFLOW_PRESET_UPDATE_CONFLICT,
                        "Workflow has local changes; confirm the current version before replacing it",
                        context={
                            "current_fingerprint": current_fingerprint,
                            "updated_at": installed.updated_at.isoformat() if installed.updated_at else "",
                        },
                    )
            elif request.confirmed_fingerprint is not None:
                raise AppException(
                    ServerErrorCode.WORKFLOW_PRESET_UPDATE_CONFLICT, "Workflow changed after confirmation"
                )

            if (
                current_fingerprint == origin.source_fingerprint == preset.source_fingerprint
                and origin.version == preset.version
            ):
                return UpdateWorkflowPresetUseCaseResponse(workflow=installed)

            replacement = preset.workflow.model_copy(
                update={
                    "id": installed.id,
                    "enabled": installed.enabled,
                    "preset_origin": WorkflowPresetOrigin(
                        preset_id=preset.preset_id,
                        version=preset.version,
                        source_fingerprint=preset.source_fingerprint,
                    ),
                }
            )
            entity = installed.model_copy(update={"workflow": replacement, "enabled": installed.enabled})
            updated = await self._uow.user_workflow_command.update(entity, request.expected_updated_at)
            await self._uow.commit()
            logger.info(
                "audit: workflow preset updated",
                extra={
                    "preset_id": str(request.preset_id),
                    "workflow_id": str(request.workflow_id),
                    "user_id": str(request.user_id),
                },
            )
            return UpdateWorkflowPresetUseCaseResponse(workflow=updated)

"""User workflow use cases."""

import logging
from datetime import datetime

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import UserId, WorkflowId
from filomesa.domain.value_objects.user_workflow_list import InvalidUserWorkflow
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

logger = logging.getLogger(__name__)


class ListUserWorkflowsUseCaseRequest(UseCaseRequest):
    """List user workflows request."""

    user_id: UserId


class ListUserWorkflowsUseCaseResponse(UseCaseResponse):
    """List user workflows response."""

    workflows: list[UserWorkflow]
    invalid_workflows: list[InvalidUserWorkflow] = []


class ListUserWorkflowsUseCase(BaseUseCase[ListUserWorkflowsUseCaseRequest, ListUserWorkflowsUseCaseResponse]):
    """Use case for listing user workflows."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: ListUserWorkflowsUseCaseRequest) -> ListUserWorkflowsUseCaseResponse:
        async with self._uow:
            result = await self._uow.user_workflow_query.list_by_user_id(request.user_id)
            return ListUserWorkflowsUseCaseResponse(
                workflows=result.workflows,
                invalid_workflows=result.invalid_workflows,
            )


class CreateUserWorkflowUseCaseRequest(UseCaseRequest):
    """Create user workflow request."""

    user_id: UserId
    workflow: WorkflowDefinition


class CreateUserWorkflowUseCaseResponse(UseCaseResponse):
    """Create user workflow response."""

    workflow: UserWorkflow


class CreateUserWorkflowUseCase(BaseUseCase[CreateUserWorkflowUseCaseRequest, CreateUserWorkflowUseCaseResponse]):
    """Use case for creating a user workflow."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: CreateUserWorkflowUseCaseRequest) -> CreateUserWorkflowUseCaseResponse:
        async with self._uow:
            if await self._uow.user_workflow_query.exists_by_id(request.user_id, request.workflow.id):
                raise AppException(ValidationErrorCode.FIELD_INVALID, "Workflow already exists")

            entity = UserWorkflow(
                id=request.workflow.id,
                user_id=request.user_id,
                workflow=request.workflow,
                enabled=request.workflow.enabled,
            )
            created = await self._uow.user_workflow_command.create(entity)
            await self._uow.commit()
            logger.info(
                "audit: workflow created",
                extra={"workflow_id": str(request.workflow.id), "user_id": str(request.user_id)},
            )
            return CreateUserWorkflowUseCaseResponse(workflow=created)


class UpdateUserWorkflowUseCaseRequest(UseCaseRequest):
    """Update user workflow request."""

    user_id: UserId
    workflow_id: WorkflowId
    workflow: WorkflowDefinition
    expected_updated_at: datetime


class UpdateUserWorkflowUseCaseResponse(UseCaseResponse):
    """Update user workflow response."""

    workflow: UserWorkflow


class UpdateUserWorkflowUseCase(BaseUseCase[UpdateUserWorkflowUseCaseRequest, UpdateUserWorkflowUseCaseResponse]):
    """Use case for updating a user workflow."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: UpdateUserWorkflowUseCaseRequest) -> UpdateUserWorkflowUseCaseResponse:
        if request.workflow.id != request.workflow_id:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "Workflow ID mismatch")

        async with self._uow:
            existing = await self._uow.user_workflow_query.get_by_id(request.user_id, request.workflow_id)
            if existing is None:
                raise AppException(ServerErrorCode.NOT_FOUND, "Workflow not found")

            entity = UserWorkflow(
                id=request.workflow.id,
                user_id=request.user_id,
                workflow=request.workflow,
                enabled=request.workflow.enabled,
                updated_at=request.expected_updated_at,
            )
            updated = await self._uow.user_workflow_command.update(entity, request.expected_updated_at)
            await self._uow.commit()
            logger.info(
                "audit: workflow updated",
                extra={"workflow_id": str(request.workflow_id), "user_id": str(request.user_id)},
            )
            return UpdateUserWorkflowUseCaseResponse(workflow=updated)


class DeleteUserWorkflowUseCaseRequest(UseCaseRequest):
    """Delete user workflow request."""

    user_id: UserId
    workflow_id: WorkflowId
    expected_updated_at: datetime


class DeleteUserWorkflowUseCaseResponse(UseCaseResponse):
    """Delete user workflow response."""

    success: bool


class DeleteUserWorkflowUseCase(BaseUseCase[DeleteUserWorkflowUseCaseRequest, DeleteUserWorkflowUseCaseResponse]):
    """Use case for deleting a user workflow."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: DeleteUserWorkflowUseCaseRequest) -> DeleteUserWorkflowUseCaseResponse:
        async with self._uow:
            try:
                await self._uow.user_workflow_command.delete(
                    request.user_id, request.workflow_id, request.expected_updated_at
                )
                await self._uow.commit()
            except AppException:
                raise
            except ValueError as exc:
                raise AppException(ServerErrorCode.NOT_FOUND, "Workflow not found") from exc
            logger.info(
                "audit: workflow deleted",
                extra={"workflow_id": str(request.workflow_id), "user_id": str(request.user_id)},
            )
            return DeleteUserWorkflowUseCaseResponse(success=True)


class SetUserWorkflowEnabledUseCaseRequest(UseCaseRequest):
    """Set workflow enabled request."""

    user_id: UserId
    workflow_id: WorkflowId
    enabled: bool
    expected_updated_at: datetime


class SetUserWorkflowEnabledUseCaseResponse(UseCaseResponse):
    """Set workflow enabled response."""

    workflow: UserWorkflow


class SetUserWorkflowEnabledUseCase(
    BaseUseCase[SetUserWorkflowEnabledUseCaseRequest, SetUserWorkflowEnabledUseCaseResponse]
):
    """Use case for updating enabled flag only."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: SetUserWorkflowEnabledUseCaseRequest) -> SetUserWorkflowEnabledUseCaseResponse:
        async with self._uow:
            existing = await self._uow.user_workflow_query.get_by_id(request.user_id, request.workflow_id)
            if existing is None:
                raise AppException(ServerErrorCode.NOT_FOUND, "Workflow not found")

            if existing.updated_at != request.expected_updated_at:
                raise AppException(ServerErrorCode.WORKFLOW_REVISION_CONFLICT, "Workflow revision is stale")

            prev_enabled = existing.enabled
            if prev_enabled == request.enabled:
                return SetUserWorkflowEnabledUseCaseResponse(workflow=existing)
            existing.set_enabled(request.enabled)
            updated = await self._uow.user_workflow_command.update(existing, request.expected_updated_at)
            await self._uow.commit()
            logger.info(
                "audit: workflow enabled toggled",
                extra={
                    "workflow_id": str(request.workflow_id),
                    "user_id": str(request.user_id),
                    "enabled_before": prev_enabled,
                    "enabled_after": request.enabled,
                },
            )
            return SetUserWorkflowEnabledUseCaseResponse(workflow=updated)

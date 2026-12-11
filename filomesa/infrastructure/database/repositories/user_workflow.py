"""User workflow repository implementation."""

from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import ColumnElement, delete, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import desc, select

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_workflow_command import (
    UserWorkflowCommandRepositoryInterface,
)
from filomesa.domain.repositories.user_workflow_query import (
    UserWorkflowQueryRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import UserId, WorkflowId
from filomesa.domain.value_objects.user_workflow_list import InvalidUserWorkflow, UserWorkflowListResult
from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from filomesa.infrastructure.database import models


class UserWorkflowRepositoryImpl(
    UserWorkflowQueryRepositoryInterface,
    UserWorkflowCommandRepositoryInterface,
):
    """SQLModel implementation of user workflow repository."""

    def __init__(self, session: AsyncSession):
        self._session = session

    def _to_entity(self, db_workflow: models.UserWorkflow) -> UserWorkflow:
        try:
            workflow = WorkflowDefinition.model_validate_json(db_workflow.workflow_json)
        except ValueError as exc:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "Stored workflow payload is invalid",
                context={"reason": str(exc)},
            ) from exc

        if workflow.enabled != db_workflow.enabled:
            workflow = workflow.model_copy(update={"enabled": db_workflow.enabled})

        return UserWorkflow(
            id=db_workflow.id,
            user_id=db_workflow.user_id,
            workflow=workflow,
            enabled=db_workflow.enabled,
            created_at=db_workflow.created_at,
            updated_at=db_workflow.updated_at,
        )

    @staticmethod
    def _to_workflow_json(entity: UserWorkflow) -> str:
        workflow_payload = entity.workflow.model_copy(update={"enabled": entity.enabled})
        return workflow_payload.model_dump_json(exclude_unset=True)

    def _to_invalid_workflow(self, db_workflow: models.UserWorkflow, exc: AppException) -> InvalidUserWorkflow:
        reason_value = exc.context.get("reason")
        reason = (
            reason_value
            if isinstance(reason_value, str) and reason_value.strip()
            else exc.message or "Stored workflow payload is invalid"
        )
        return InvalidUserWorkflow(
            id=db_workflow.id,
            enabled=db_workflow.enabled,
            reason=reason,
            raw_workflow_json=db_workflow.workflow_json,
            created_at=db_workflow.created_at,
            updated_at=db_workflow.updated_at,
        )

    async def list_by_user_id(self, user_id: UserId) -> UserWorkflowListResult:
        statement = (
            select(models.UserWorkflow)
            .where(models.UserWorkflow.user_id == user_id)
            .order_by(desc(models.UserWorkflow.updated_at))
        )
        result = await self._session.execute(statement)
        workflows: list[UserWorkflow] = []
        invalid_workflows: list[InvalidUserWorkflow] = []
        for item in result.scalars().all():
            try:
                workflows.append(self._to_entity(item))
            except AppException as exc:
                invalid_workflows.append(self._to_invalid_workflow(item, exc))
        return UserWorkflowListResult(workflows=workflows, invalid_workflows=invalid_workflows)

    async def get_by_id(self, user_id: UserId, workflow_id: WorkflowId) -> UserWorkflow | None:
        statement = (
            select(models.UserWorkflow)
            .where(
                models.UserWorkflow.user_id == user_id,
                models.UserWorkflow.id == workflow_id,
            )
            .execution_options(populate_existing=True)
        )
        result = await self._session.execute(statement)
        db_workflow = result.scalars().first()
        if db_workflow is None:
            return None
        return self._to_entity(db_workflow)

    async def exists_by_id(self, user_id: UserId, workflow_id: WorkflowId) -> bool:
        statement = select(models.UserWorkflow.id).where(
            models.UserWorkflow.user_id == user_id,
            models.UserWorkflow.id == workflow_id,
        )
        result = await self._session.execute(statement)
        return result.scalar_one_or_none() is not None

    async def create(self, workflow: UserWorkflow) -> UserWorkflow:
        now = datetime.now(UTC)
        db_workflow = models.UserWorkflow(
            id=workflow.id,
            user_id=workflow.user_id,
            workflow_json=self._to_workflow_json(workflow),
            enabled=workflow.enabled,
            created_at=workflow.created_at or now,
            updated_at=workflow.updated_at or now,
        )
        self._session.add(db_workflow)
        return self._to_entity(db_workflow)

    async def update(self, workflow: UserWorkflow, expected_updated_at: datetime) -> UserWorkflow:
        now = datetime.now(UTC)
        expected_utc = expected_updated_at.astimezone(UTC)
        updated_at = max(now, expected_utc + timedelta(microseconds=1))
        statement = (
            update(models.UserWorkflow)
            .where(
                cast(ColumnElement[bool], models.UserWorkflow.user_id == workflow.user_id),
                cast(ColumnElement[bool], models.UserWorkflow.id == workflow.id),
                cast(ColumnElement[bool], models.UserWorkflow.updated_at == expected_utc),
            )
            .values(
                workflow_json=self._to_workflow_json(workflow),
                enabled=workflow.enabled,
                updated_at=updated_at,
            )
            .returning(models.UserWorkflow)
        )
        result = await self._session.execute(statement)
        db_workflow = result.scalar_one_or_none()
        if db_workflow is None:
            exists = await self.exists_by_id(workflow.user_id, workflow.id)
            code = ServerErrorCode.WORKFLOW_REVISION_CONFLICT if exists else ServerErrorCode.NOT_FOUND
            raise AppException(
                code, "Workflow changed before the update could be applied" if exists else "Workflow not found"
            )
        return self._to_entity(db_workflow)

    async def delete(self, user_id: UserId, workflow_id: WorkflowId, expected_updated_at: datetime) -> None:
        expected_utc = expected_updated_at.astimezone(UTC)
        statement = delete(models.UserWorkflow).where(
            cast(ColumnElement[bool], models.UserWorkflow.user_id == user_id),
            cast(ColumnElement[bool], models.UserWorkflow.id == workflow_id),
            cast(ColumnElement[bool], models.UserWorkflow.updated_at == expected_utc),
        )
        result = await self._session.execute(statement)
        row_count = cast("int", cast("Any", result).rowcount)
        if row_count != 1:
            exists = await self.exists_by_id(user_id, workflow_id)
            code = ServerErrorCode.WORKFLOW_REVISION_CONFLICT if exists else ServerErrorCode.NOT_FOUND
            raise AppException(code, "Workflow changed before deletion" if exists else "Workflow not found")

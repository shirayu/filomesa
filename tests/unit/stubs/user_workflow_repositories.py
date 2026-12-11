"""Stub implementations for user workflow repository interfaces."""

from datetime import UTC, datetime, timedelta

from filomesa.domain.entities.user_workflow import UserWorkflow
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_workflow_command import UserWorkflowCommandRepositoryInterface
from filomesa.domain.repositories.user_workflow_query import UserWorkflowQueryRepositoryInterface
from filomesa.domain.value_objects.identifiers import UserId, WorkflowId
from filomesa.domain.value_objects.user_workflow_list import UserWorkflowListResult


class StubUserWorkflowQueryRepository(UserWorkflowQueryRepositoryInterface):
    """In-memory query repository for user workflows."""

    def __init__(self) -> None:
        self._workflows: dict[tuple[UserId, WorkflowId], UserWorkflow] = {}

    async def list_by_user_id(self, user_id: UserId) -> UserWorkflowListResult:
        return UserWorkflowListResult(
            workflows=[workflow for (uid, _), workflow in self._workflows.items() if uid == user_id],
        )

    async def get_by_id(self, user_id: UserId, workflow_id: WorkflowId) -> UserWorkflow | None:
        return self._workflows.get((user_id, workflow_id))

    async def exists_by_id(self, user_id: UserId, workflow_id: WorkflowId) -> bool:
        return (user_id, workflow_id) in self._workflows


class StubUserWorkflowCommandRepository(UserWorkflowCommandRepositoryInterface):
    """In-memory command repository for user workflows."""

    def __init__(self, query_repo: StubUserWorkflowQueryRepository) -> None:
        self._workflows = query_repo._workflows

    async def create(self, workflow: UserWorkflow) -> UserWorkflow:
        self._workflows[(workflow.user_id, workflow.id)] = workflow
        return workflow

    async def update(self, workflow: UserWorkflow, expected_updated_at: datetime) -> UserWorkflow:
        key = (workflow.user_id, workflow.id)
        if key not in self._workflows:
            raise AppException(ServerErrorCode.NOT_FOUND, "Workflow not found")
        existing = self._workflows[key]
        if existing.updated_at != expected_updated_at:
            raise AppException(ServerErrorCode.WORKFLOW_REVISION_CONFLICT, "Workflow revision is stale")
        if workflow.created_at is None:
            workflow.created_at = existing.created_at
        workflow.updated_at = max(datetime.now(UTC), expected_updated_at + timedelta(microseconds=1))
        self._workflows[key] = workflow
        return workflow

    async def delete(self, user_id: UserId, workflow_id: WorkflowId, expected_updated_at: datetime) -> None:
        key = (user_id, workflow_id)
        if key not in self._workflows:
            raise AppException(ServerErrorCode.NOT_FOUND, "Workflow not found")
        if self._workflows[key].updated_at != expected_updated_at:
            raise AppException(ServerErrorCode.WORKFLOW_REVISION_CONFLICT, "Workflow revision is stale")
        self._workflows.pop(key, None)

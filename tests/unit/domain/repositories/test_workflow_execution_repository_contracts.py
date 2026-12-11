"""Contract tests for workflow execution repository interfaces."""

from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.workflow_execution_command import (
    WorkflowExecutionCommandRepositoryInterface,
)
from filomesa.domain.repositories.workflow_execution_query import (
    WorkflowExecutionQueryRepositoryInterface,
)
from filomesa.infrastructure.database.repositories.workflow_execution import (
    WorkflowExecutionRepositoryImpl,
)
from tests.unit.stubs.workflow_execution_repositories import (
    StubWorkflowExecutionCommandRepository,
    StubWorkflowExecutionQueryRepository,
)


def test_stub_workflow_execution_command_repository_matches_contract() -> None:
    command_repo = StubWorkflowExecutionCommandRepository()
    assert isinstance(command_repo, WorkflowExecutionCommandRepositoryInterface)


def test_stub_workflow_execution_query_repository_matches_contract() -> None:
    command_repo = StubWorkflowExecutionCommandRepository()
    query_repo = StubWorkflowExecutionQueryRepository(command_repo)
    assert isinstance(query_repo, WorkflowExecutionQueryRepositoryInterface)


def test_sqlalchemy_workflow_execution_repository_matches_both_contracts() -> None:
    db_session = AsyncMock(spec=AsyncSession)
    repository = WorkflowExecutionRepositoryImpl(db_session)

    assert isinstance(repository, WorkflowExecutionCommandRepositoryInterface)
    assert isinstance(repository, WorkflowExecutionQueryRepositoryInterface)

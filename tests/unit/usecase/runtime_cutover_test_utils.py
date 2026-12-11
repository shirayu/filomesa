"""Shared runtime cutover test setup."""

from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.usecase.operate_runtime_cutover import CreateRuntimeCutoverRequest, CreateRuntimeCutoverUseCase
from tests.unit.stubs.unit_of_work import StubUnitOfWork


async def create_cutover(uow: StubUnitOfWork) -> RuntimeCutoverRecord:
    """Create the standard planned cutover used by runtime cutover tests."""
    response = await CreateRuntimeCutoverUseCase(uow).execute(
        CreateRuntimeCutoverRequest(
            environment_identity="production",
            deployment_identity="deployment-a",
            migration_identity="migration-15",
            schema_identity="schema-15",
            release_identity="release-a",
            proof={"ticket": "change-1"},
        )
    )
    return response.cutover

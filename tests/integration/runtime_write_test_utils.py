"""Canonical runtime-write capability construction for integration tests."""

from collections.abc import Callable

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.infrastructure.database.runtime_write_contract import (
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
)
from filomesa.infrastructure.database.unit_of_work import (
    RuntimeWriteUnitOfWork,
    RuntimeWriteUnitOfWorkIssuer,
)
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN


def create_runtime_write_uow(
    session_factory: Callable[[], AsyncSession],
) -> RuntimeWriteUnitOfWork:
    """Issue a recovery-owned runtime-write UOW for a test transaction."""
    return RuntimeWriteUnitOfWorkIssuer(
        session_factory,
        SecretStr(TEST_RUNTIME_WRITE_TOKEN),
        RuntimeWriteOwnerProof(
            issuer_id=RuntimeWriteIssuerId.RECOVERY,
            identity="integration-test-recovery",
        ),
    ).issue()

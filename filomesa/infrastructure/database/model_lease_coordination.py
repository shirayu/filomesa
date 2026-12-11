"""PostgreSQL model-scoped advisory-lock coordination."""

from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.model_lease_coordination import (
    ModelLeaseCoordinationInterface,
    ModelLeaseCoordinationLockInterface,
)
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import MODEL_LEASE_COORDINATION_TIMEOUT, ModelLeaseErrorKind


class SqlAlchemyModelLeaseCoordination(ModelLeaseCoordinationInterface):
    """Hold a PostgreSQL transaction advisory lock for one canonical model."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def lock(self, model_identifier: ModelIdentifier) -> ModelLeaseCoordinationLockInterface:
        return _ModelLeaseLock(self._session, model_identifier.to_wire_value())


class _ModelLeaseLock(ModelLeaseCoordinationLockInterface):
    def __init__(self, session: AsyncSession, model_id: WireModelId) -> None:
        self._session = session
        self._model_id = model_id

    async def __aenter__(self) -> ModelLeaseCoordinationLockInterface:
        timeout_ms = str(int(MODEL_LEASE_COORDINATION_TIMEOUT.total_seconds() * 1000)) + "ms"
        # lint: raw-sql-exempt - PostgreSQL set_config and advisory locks coordinate model leases.
        await self._session.execute(
            text("SELECT set_config('lock_timeout', :timeout, true)"),
            {"timeout": timeout_ms},
        )
        try:
            # lint: raw-sql-exempt - PostgreSQL set_config and advisory locks coordinate model leases.
            await self._session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:model_id, 0))"),
                {"model_id": self._model_id},
            )
        except DBAPIError as error:
            if _is_lock_timeout(error):
                raise AppException(
                    DatabaseErrorCode.QUERY_ERROR,
                    "Model lease coordination timed out",
                    context={"lease_error": ModelLeaseErrorKind.COORDINATION_TIMEOUT.value},
                ) from error
            raise
        return self

    async def __aexit__(self, exc_type: Any, exc_value: Any, traceback: Any) -> None:
        """Transaction commit or rollback releases the transaction-scoped lock."""
        _ = (exc_type, exc_value, traceback)


def _is_lock_timeout(error: DBAPIError) -> bool:
    return getattr(error.orig, "sqlstate", None) == "55P03"

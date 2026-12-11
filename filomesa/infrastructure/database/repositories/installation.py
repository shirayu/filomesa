"""PostgreSQL adapter for the singleton installation state."""

from __future__ import annotations

from typing import Any, cast

from pydantic import ValidationError
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.installation_repository import InstallationRepositoryInterface
from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus
from filomesa.infrastructure.database.config_models import InstallationStateModel


class InstallationRepositoryImpl(InstallationRepositoryInterface):
    """Persist installation lifecycle transitions in the caller's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self) -> InstallationState | None:
        """Read and validate the singleton state."""
        result = await self._session.execute(
            select(InstallationStateModel).where(InstallationStateModel.id == 1)  # pyright: ignore[reportArgumentType]  # SQLModel column typing is incomplete
        )
        model = result.scalar_one_or_none()
        if model is None:
            return None
        try:
            # The persisted column is intentionally VARCHAR for migration
            # compatibility, so SQLAlchemy returns its value as ``str`` even
            # though the model annotation is the closed domain enum. Read the
            # fields directly and normalize the boundary before validation;
            # serializing the SQLModel first emits a Pydantic warning.
            return InstallationState(
                status=InstallationStatus(model.status),
                completed_at=model.completed_at,
                created_at=model.created_at,
            )
        except (AttributeError, TypeError, ValueError, ValidationError) as error:
            raise AppException(
                DatabaseErrorCode.INSTALLATION_INCOMPLETE,
                "Persisted installation state is invalid",
            ) from error

    async def complete(self, *, expected_status: InstallationStatus) -> bool:
        """Advance PENDING exactly once and let the database provide the timestamp."""
        if expected_status is not InstallationStatus.PENDING:
            return False
        result = await self._session.execute(
            update(InstallationStateModel)
            .where(
                InstallationStateModel.id == 1,  # pyright: ignore[reportArgumentType]  # SQLModel column typing is incomplete
                InstallationStateModel.status == expected_status,  # pyright: ignore[reportArgumentType]  # SQLModel column typing is incomplete
            )
            .values(status=InstallationStatus.COMPLETED, completed_at=func.now())
        )
        return cast(Any, result).rowcount == 1


__all__ = ["InstallationRepositoryImpl"]

"""Operator-callable adapter for the database-owned password reset operation."""

from __future__ import annotations

from typing import cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.operator_password_reset_repository import (
    OperatorPasswordResetOutcome,
    OperatorPasswordResetRepositoryInterface,
)
from filomesa.infrastructure.database.current_operator_password_reset_artifacts import (
    OPERATOR_PASSWORD_RESET_FUNCTION,
)


class OperatorPasswordResetRepositoryImpl(OperatorPasswordResetRepositoryInterface):
    """Call the SECURITY DEFINER function that owns the credential and session change."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def reset_password(self, *, username: str, password_hash: str) -> OperatorPasswordResetOutcome:
        # lint: raw-sql-exempt - PostgreSQL SECURITY DEFINER function owns atomic operator credential reset.
        result = await self._session.execute(
            text(f"SELECT {OPERATOR_PASSWORD_RESET_FUNCTION}(:p_username, :p_password_hash)"),
            {"p_username": username, "p_password_hash": password_hash},
        )
        return OperatorPasswordResetOutcome(cast(str, result.scalar_one()))


__all__ = ["OperatorPasswordResetRepositoryImpl"]

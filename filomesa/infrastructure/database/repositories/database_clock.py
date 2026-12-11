"""Database server clock repository implementation."""

from datetime import datetime

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.repositories.database_clock import DatabaseClockInterface


class DatabaseClockRepository(DatabaseClockInterface):
    """Read PostgreSQL's transaction clock through the active session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_now(self) -> datetime:
        """Return the database clock used for expiry admission decisions."""
        return (await self._session.execute(select(func.current_timestamp()))).scalar_one()

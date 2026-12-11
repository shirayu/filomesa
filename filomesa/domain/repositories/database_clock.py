"""Database server clock port used for persistence-bound decisions."""

from datetime import datetime
from typing import Protocol, runtime_checkable


@runtime_checkable
class DatabaseClockInterface(Protocol):
    """Read the database server time for one active unit of work."""

    async def get_now(self) -> datetime:
        """Return the current database timestamp."""
        ...  # pragma: no cover

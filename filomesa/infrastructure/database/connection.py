from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlmodel import SQLModel

# Import models module to register them with SQLModel
import filomesa.infrastructure.database.models  # pyright: ignore[reportUnusedImport] # noqa:  F401


class DatabaseManager:
    """Manages database connections and operations."""

    def __init__(self, database_url: str, echo: bool = False):
        self._engine: AsyncEngine | None = None
        self._database_url = database_url
        self._echo = echo

    @property
    def database_url(self) -> str:
        """Return the configured database URL."""
        return self._database_url

    @property
    def engine(self) -> AsyncEngine:
        """Get the database engine, creating it if necessary."""
        if self._engine is None:
            self._engine = create_async_engine(self._database_url, echo=self._echo, hide_parameters=True)
        return self._engine

    async def create_tables(self):
        """Create all database tables."""
        async with self.engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)

    async def drop_tables(self):
        """Drop all database tables."""
        async with self.engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.drop_all)

    async def close(self):
        """Close the database connection."""
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None


def create_database_manager(database_url: str, echo: bool = False) -> DatabaseManager:
    """Create a database manager instance."""
    return DatabaseManager(database_url, echo)

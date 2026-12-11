"""Tests for infrastructure/database/connection.py module."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

import filomesa.infrastructure.database.connection as connection_module
from filomesa.infrastructure.database.connection import (
    DatabaseManager,
    create_database_manager,
)

_PG_URL = "postgresql+asyncpg://filomesa:password@localhost:5432/filomesa"


class TestDatabaseManager:
    """Test DatabaseManager class."""

    def test_init(self):
        manager = DatabaseManager(_PG_URL, echo=True)

        assert manager._database_url == _PG_URL
        assert manager._echo is True
        assert manager._engine is None

    def test_engine_property_creates_engine_on_first_access(self):
        manager = DatabaseManager(_PG_URL)

        assert manager._engine is None

        engine = manager.engine
        assert isinstance(engine, AsyncEngine)
        assert manager._engine is not None

    def test_engine_property_returns_same_instance(self):
        manager = DatabaseManager(_PG_URL)

        engine1 = manager.engine
        engine2 = manager.engine

        assert engine1 is engine2

    def test_engine_creation_uses_create_async_engine(self):
        manager = DatabaseManager(_PG_URL, echo=True)

        with patch.object(connection_module, "create_async_engine") as mock_create:
            mock_create.return_value = MagicMock(spec=AsyncEngine)
            _ = manager.engine

        mock_create.assert_called_once_with(_PG_URL, echo=True, hide_parameters=True)

    @pytest.mark.asyncio
    async def test_create_tables(self):
        manager = DatabaseManager(_PG_URL)

        mock_engine = MagicMock()
        mock_conn = AsyncMock()
        mock_begin = AsyncMock()
        mock_begin.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_begin.__aexit__ = AsyncMock()
        mock_engine.begin.return_value = mock_begin

        with patch.object(manager, "_engine", mock_engine):
            await manager.create_tables()

        mock_engine.begin.assert_called_once()
        mock_conn.run_sync.assert_called_once()

    @pytest.mark.asyncio
    async def test_drop_tables(self):
        manager = DatabaseManager(_PG_URL)

        mock_engine = MagicMock()
        mock_conn = AsyncMock()
        mock_begin = AsyncMock()
        mock_begin.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_begin.__aexit__ = AsyncMock()
        mock_engine.begin.return_value = mock_begin

        with patch.object(manager, "_engine", mock_engine):
            await manager.drop_tables()

        mock_engine.begin.assert_called_once()
        mock_conn.run_sync.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_disposes_engine(self):
        manager = DatabaseManager(_PG_URL)

        _ = manager.engine
        assert manager._engine is not None

        await manager.close()

        assert manager._engine is None

    @pytest.mark.asyncio
    async def test_close_without_engine(self):
        manager = DatabaseManager(_PG_URL)

        assert manager._engine is None

        await manager.close()

        assert manager._engine is None

    @pytest.mark.asyncio
    async def test_close_is_idempotent(self):
        manager = DatabaseManager(_PG_URL)
        _ = manager.engine

        await manager.close()
        assert manager._engine is None

        await manager.close()
        assert manager._engine is None

    def test_create_database_manager_factory(self):
        manager = create_database_manager(_PG_URL, echo=True)

        assert isinstance(manager, DatabaseManager)
        assert manager._database_url == _PG_URL
        assert manager._echo is True

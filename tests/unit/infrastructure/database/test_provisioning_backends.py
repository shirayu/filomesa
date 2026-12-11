"""Unit tests for provisioning_backends.py uncovered branches."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import SecretStr

from filomesa.infrastructure.database.provisioning_backends import (
    InitializedDatabase,
    PostgreSQLProvisioningBackend,
    _check_database_health,
    _ensure_admin_user_exists,
    _seed_default_config,
    _verify_fresh_database_ready_for_stamp,
)
from filomesa.infrastructure.database.schema_verification import SchemaDrift


def _no_drift() -> SchemaDrift:
    return SchemaDrift()


def _drift() -> SchemaDrift:
    return SchemaDrift(missing_tables=["runtime_write_epochs"])


def _make_settings() -> MagicMock:
    settings = MagicMock()
    settings.llm_provider.provider_type = "openai_compatible"
    settings.llm_provider.base_url = "http://localhost:8000/v1"
    settings.llm_provider.api_key = None
    settings.llm_provider.timeout = 30
    settings.llm_provider.model_management_url = "http://localhost:8000"
    settings.runtime_write.epoch_token = SecretStr("unit-test-runtime-write-token-000000000000000000")
    return settings


class TestPostgreSQLProvisioningBackendDatabaseExists:
    def test_database_exists_always_returns_false(self) -> None:
        """PostgreSQLProvisioningBackend.database_exists should always return False."""
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        settings = _make_settings()

        backend = PostgreSQLProvisioningBackend(db_manager, settings)
        assert backend.database_exists() is False

    @pytest.mark.asyncio
    async def test_is_database_empty_delegates_to_schema_probe(self) -> None:
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        settings = _make_settings()
        backend = PostgreSQLProvisioningBackend(db_manager, settings)

        with patch(
            "filomesa.infrastructure.database.provisioning_backends._database_is_empty",
            new=AsyncMock(return_value=True),
        ) as database_is_empty:
            assert await backend.is_database_empty() is True

        database_is_empty.assert_awaited_once_with(db_manager)


class TestPostgreSQLProvisioningBackendInitializeDatabase:
    @pytest.mark.asyncio
    async def test_initialize_database_installs_current_artifacts_without_legacy_runner(self) -> None:
        """Fresh initialization should create metadata, install current artifacts, seed config, and stamp the head."""
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        db_manager.create_tables = AsyncMock()
        settings = _make_settings()

        backend = PostgreSQLProvisioningBackend(db_manager, settings)

        uow = MagicMock()
        uow.__aenter__ = AsyncMock(return_value=uow)
        uow.__aexit__ = AsyncMock(return_value=None)
        uow.run_sync = AsyncMock(side_effect=[None, None])
        uow.commit = AsyncMock()

        with (
            patch(
                "filomesa.infrastructure.database.provisioning_backends._database_is_empty",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "filomesa.infrastructure.database.provisioning_backends.provision_capability_roles",
                new=AsyncMock(),
            ) as provision_capability_roles,
            patch.object(backend, "install_current_artifacts", new=AsyncMock()) as install_current_artifacts,
            patch(
                "filomesa.infrastructure.database.provisioning_backends._seed_default_config",
                new=AsyncMock(),
            ) as seed_default_config,
            patch.object(backend, "_seed_initial_installation_state", new=AsyncMock()) as seed_installation_state,
            patch("filomesa.infrastructure.database.provisioning_backends.SqlAlchemyUnitOfWork", return_value=uow),
        ):
            result = await backend.initialize_database()

        assert result is not None
        assert result.url == db_manager.database_url
        db_manager.create_tables.assert_awaited_once()
        provision_capability_roles.assert_awaited_once_with("postgresql+asyncpg://user:pass@localhost/postgres")
        install_current_artifacts.assert_awaited_once()
        seed_default_config.assert_awaited_once_with(db_manager, settings)
        seed_installation_state.assert_awaited_once()
        assert uow.run_sync.await_count == 2
        uow.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_initialize_database_returns_none_on_exception(self) -> None:
        """initialize_database should return None when an exception is raised."""
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        db_manager.create_tables = AsyncMock(side_effect=RuntimeError("connection refused"))
        settings = _make_settings()

        backend = PostgreSQLProvisioningBackend(db_manager, settings)
        with (
            patch(
                "filomesa.infrastructure.database.provisioning_backends._database_is_empty",
                new=AsyncMock(return_value=True),
            ),
            patch(
                "filomesa.infrastructure.database.provisioning_backends.provision_capability_roles",
                new=AsyncMock(),
            ),
        ):
            result = await backend.initialize_database()

        assert result is None

    @pytest.mark.asyncio
    async def test_initialize_database_rejects_non_empty_schema_before_create_tables(self) -> None:
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        db_manager.create_tables = AsyncMock()
        backend = PostgreSQLProvisioningBackend(db_manager, _make_settings())

        with patch(
            "filomesa.infrastructure.database.provisioning_backends._database_is_empty",
            new=AsyncMock(return_value=False),
        ):
            result = await backend.initialize_database()

        assert result is None
        db_manager.create_tables.assert_not_awaited()


class TestPostgreSQLProvisioningBackendFinalizeDatabase:
    @pytest.mark.asyncio
    async def test_finalize_verifies_required_state_before_stamping(self) -> None:
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        uow = MagicMock()
        uow.__aenter__ = AsyncMock(return_value=uow)
        uow.__aexit__ = AsyncMock(return_value=None)
        uow.run_sync = AsyncMock(side_effect=[None])
        uow.installation.complete = AsyncMock(return_value=True)
        uow.commit = AsyncMock()
        backend = PostgreSQLProvisioningBackend(db_manager, _make_settings())

        from filomesa.infrastructure.database.provisioning_backends import InitializedDatabase

        with patch("filomesa.infrastructure.database.provisioning_backends.SqlAlchemyUnitOfWork", return_value=uow):
            result = await backend.finalize_database(InitializedDatabase(url=db_manager.database_url))

        assert result is True
        assert uow.run_sync.await_count == 1
        uow.installation.complete.assert_awaited_once()
        uow.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_finalize_failure_does_not_continue_to_stamp(self) -> None:
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        uow = MagicMock()
        uow.__aenter__ = AsyncMock(return_value=uow)
        uow.__aexit__ = AsyncMock(return_value=None)
        uow.run_sync = AsyncMock(side_effect=RuntimeError("admin missing"))
        uow.installation.complete = AsyncMock()
        backend = PostgreSQLProvisioningBackend(db_manager, _make_settings())

        from filomesa.infrastructure.database.provisioning_backends import InitializedDatabase

        with patch("filomesa.infrastructure.database.provisioning_backends.SqlAlchemyUnitOfWork", return_value=uow):
            result = await backend.finalize_database(InitializedDatabase(url=db_manager.database_url))

        assert result is False
        uow.run_sync.assert_awaited_once()
        uow.installation.complete.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_finalize_returns_false_when_pending_installation_update_did_not_match(self) -> None:
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        uow = MagicMock()
        uow.__aenter__ = AsyncMock(return_value=uow)
        uow.__aexit__ = AsyncMock(return_value=None)
        uow.run_sync = AsyncMock()
        uow.installation.complete = AsyncMock(return_value=False)
        backend = PostgreSQLProvisioningBackend(db_manager, _make_settings())

        with patch("filomesa.infrastructure.database.provisioning_backends.SqlAlchemyUnitOfWork", return_value=uow):
            result = await backend.finalize_database(InitializedDatabase(url=db_manager.database_url))

        assert result is False
        uow.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_finalize_refuses_a_target_other_than_the_initialized_database(self) -> None:
        """Stamping a database the backend did not initialize would mark the wrong target current."""
        db_manager = MagicMock()
        db_manager.database_url = "postgresql+asyncpg://user:pass@localhost/test"
        backend = PostgreSQLProvisioningBackend(db_manager, _make_settings())

        from filomesa.infrastructure.database.provisioning_backends import InitializedDatabase

        result = await backend.finalize_database(
            InitializedDatabase(url="postgresql+asyncpg://user:pass@localhost/other")
        )

        assert result is False
        db_manager.engine.begin.assert_not_called()


class TestPostgreSQLProvisioningBackendCheckMigrationHead:
    @pytest.mark.asyncio
    async def test_delegates_the_read_only_head_comparison(self) -> None:
        db_manager = MagicMock()
        backend = PostgreSQLProvisioningBackend(db_manager, _make_settings())
        expected = MagicMock()

        with patch(
            "filomesa.infrastructure.database.provisioning_backends.check_database_migration_head",
            new=AsyncMock(return_value=expected),
        ) as check_head:
            result = await backend.check_migration_head()

        assert result is expected
        check_head.assert_awaited_once_with(db_manager)


class TestVerifyFreshDatabaseReadyForStamp:
    """A fresh database must be schema-current, epoch-ready, and pending before its head is stamped.

    Admin existence is intentionally not checked here: adminless `db provision` must reach a
    stamped current head without an administrator.
    """

    @staticmethod
    def _connection(*, epoch_count: int) -> MagicMock:
        connection = MagicMock()
        connection.scalar.side_effect = [epoch_count, True]
        return connection

    def test_accepts_a_database_with_current_shape_and_one_epoch(self) -> None:
        from filomesa.infrastructure.database.provisioning_backends import (
            _verify_fresh_database_ready_for_stamp,
        )

        connection = self._connection(epoch_count=1)

        with patch(
            "filomesa.infrastructure.database.provisioning_backends.verify_schema",
            return_value=_no_drift(),
        ):
            _verify_fresh_database_ready_for_stamp(connection)

        # Epoch and installation readiness are checked before stamping; admin is not required.
        assert connection.scalar.call_count == 2

    def test_rejects_schema_drift_before_reading_any_row(self) -> None:
        from filomesa.domain.errors.codes import DatabaseErrorCode
        from filomesa.domain.errors.exceptions import AppException
        from filomesa.infrastructure.database.provisioning_backends import (
            _verify_fresh_database_ready_for_stamp,
        )

        connection = MagicMock()

        with (
            patch(
                "filomesa.infrastructure.database.provisioning_backends.verify_schema",
                return_value=_drift(),
            ),
            pytest.raises(AppException) as exc_info,
        ):
            _verify_fresh_database_ready_for_stamp(connection)

        assert exc_info.value.error_code is DatabaseErrorCode.QUERY_ERROR
        connection.scalar.assert_not_called()

    @pytest.mark.parametrize(
        "epoch_count",
        [pytest.param(0, id="no-active-epoch"), pytest.param(2, id="two-active-epochs")],
    )
    def test_requires_exactly_one_active_runtime_write_epoch(self, epoch_count: int) -> None:
        from filomesa.domain.errors.codes import DatabaseErrorCode
        from filomesa.domain.errors.exceptions import AppException
        from filomesa.infrastructure.database.provisioning_backends import (
            _verify_fresh_database_ready_for_stamp,
        )

        connection = self._connection(epoch_count=epoch_count)

        with (
            patch(
                "filomesa.infrastructure.database.provisioning_backends.verify_schema",
                return_value=_no_drift(),
            ),
            pytest.raises(AppException) as exc_info,
        ):
            _verify_fresh_database_ready_for_stamp(connection)

        assert exc_info.value.error_code is DatabaseErrorCode.QUERY_ERROR
        assert "active runtime-write epoch" in (exc_info.value.message or "")


class TestVerifyAdminReadyForCompletion:
    """Installation completion requires an active admin user."""

    def test_accepts_a_database_with_an_active_admin(self) -> None:
        from filomesa.infrastructure.database.provisioning_backends import (
            _verify_admin_ready_for_completion,
        )

        connection = MagicMock()
        connection.scalar.return_value = True

        _verify_admin_ready_for_completion(connection)

        connection.scalar.assert_called_once()

    def test_rejects_a_database_without_an_active_admin(self) -> None:
        from filomesa.domain.errors.codes import DatabaseErrorCode
        from filomesa.domain.errors.exceptions import AppException
        from filomesa.infrastructure.database.provisioning_backends import (
            _verify_admin_ready_for_completion,
        )

        connection = MagicMock()
        connection.scalar.return_value = False

        with pytest.raises(AppException) as exc_info:
            _verify_admin_ready_for_completion(connection)

        assert exc_info.value.error_code is DatabaseErrorCode.QUERY_ERROR


class TestSeedDefaultConfig:
    @pytest.mark.asyncio
    async def test_seed_skips_when_config_already_exists(self) -> None:
        """_seed_default_config should do nothing when SystemConfig row already exists."""
        db_manager = MagicMock()
        settings = _make_settings()

        existing_config = MagicMock()
        mock_session = AsyncMock()
        mock_session.get.return_value = existing_config
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        with patch("filomesa.infrastructure.database.provisioning_backends.AsyncSession", return_value=mock_session):
            await _seed_default_config(db_manager, settings)

        mock_session.add.assert_not_called()
        mock_session.commit.assert_not_called()


class TestCheckSchema:
    @pytest.mark.asyncio
    async def test_check_schema_delegates_to_verify_schema(self) -> None:
        """check_schema should run verify_schema via run_sync and return its result."""
        from filomesa.infrastructure.database.schema_verification import SchemaDrift

        expected_drift = SchemaDrift(missing_tables=["t"])
        db_manager = MagicMock()
        settings = _make_settings()

        async_conn = AsyncMock()
        async_conn.run_sync = AsyncMock(return_value=expected_drift)
        engine_cm = AsyncMock()
        engine_cm.__aenter__ = AsyncMock(return_value=async_conn)
        engine_cm.__aexit__ = AsyncMock(return_value=None)
        db_manager.engine.begin.return_value = engine_cm

        backend = PostgreSQLProvisioningBackend(db_manager, settings)
        result = await backend.check_schema()

        assert result is expected_drift


class TestEnsureAdminUserExists:
    @pytest.mark.asyncio
    async def test_returns_false_when_no_admin_user(self) -> None:
        """_ensure_admin_user_exists should return False and log when no admin found."""
        db_manager = MagicMock()

        mock_scalars = MagicMock()
        mock_scalars.first.return_value = None
        mock_result = MagicMock()
        mock_result.scalars.return_value = mock_scalars

        mock_session = AsyncMock()
        mock_session.execute = AsyncMock(return_value=mock_result)
        mock_session.__aenter__ = AsyncMock(return_value=mock_session)
        mock_session.__aexit__ = AsyncMock(return_value=None)

        with patch("filomesa.infrastructure.database.provisioning_backends.AsyncSession", return_value=mock_session):
            result = await _ensure_admin_user_exists(db_manager)

        assert result is False


class TestCheckDatabaseHealth:
    @pytest.mark.asyncio
    async def test_returns_false_on_exception(self) -> None:
        """_check_database_health should return False when an exception is raised."""
        db_manager = MagicMock()

        with patch(
            "filomesa.infrastructure.database.provisioning_backends._ensure_admin_user_exists",
            new_callable=AsyncMock,
            side_effect=RuntimeError("DB unreachable"),
        ):
            result = await _check_database_health(db_manager)

        assert result is False

    @pytest.mark.asyncio
    async def test_returns_false_when_no_admin_user(self) -> None:
        """_check_database_health should return False when no admin user exists."""
        db_manager = MagicMock()

        with patch(
            "filomesa.infrastructure.database.provisioning_backends._ensure_admin_user_exists",
            new_callable=AsyncMock,
            return_value=False,
        ):
            result = await _check_database_health(db_manager)

        assert result is False


class TestCheckDatabaseConnection:
    @pytest.mark.asyncio
    async def test_returns_false_on_connection_exception(self) -> None:
        """Runtime connection failures must not expose driver exceptions to callers."""
        db_manager = MagicMock()
        db_manager.engine.connect.side_effect = RuntimeError("connection details")

        result = await PostgreSQLProvisioningBackend(db_manager, _make_settings()).check_database_connection()

        assert result is False


@pytest.mark.asyncio
async def test_backend_active_admin_check_delegates_to_admin_probe() -> None:
    db_manager = MagicMock()
    backend = PostgreSQLProvisioningBackend(db_manager, _make_settings())
    with patch(
        "filomesa.infrastructure.database.provisioning_backends._ensure_admin_user_exists",
        new=AsyncMock(return_value=True),
    ) as ensure_admin:
        assert await backend.check_active_admin_user() is True
    ensure_admin.assert_awaited_once_with(db_manager)


def test_fresh_database_stamp_requires_pending_installation() -> None:
    connection = MagicMock()
    connection.scalar.side_effect = [1, False]
    with patch(
        "filomesa.infrastructure.database.provisioning_backends.verify_schema",
        return_value=_no_drift(),
    ):
        with pytest.raises(Exception, match="pending installation"):
            _verify_fresh_database_ready_for_stamp(connection)

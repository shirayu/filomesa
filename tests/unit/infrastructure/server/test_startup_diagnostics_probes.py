"""Behavioral coverage for read-only startup prerequisite probes."""

from importlib import import_module
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.database.schema_verification import SchemaDrift


def _diagnostic_probes() -> Any:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    from tests.settings_factory import make_test_settings

    probes._settings = make_test_settings()
    probes._db_manager = MagicMock()
    probes._recovery_wiring_checker = lambda: True
    return probes


@pytest.mark.asyncio
async def test_read_only_probes_constructs_and_closes_its_database_manager(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    manager = MagicMock()
    manager.close = AsyncMock()
    manager_factory = MagicMock(return_value=manager)
    monkeypatch.setattr(module, "DatabaseManager", manager_factory)

    probes = module.ReadOnlyStartupProbes("postgresql://runtime", AsyncMock(), lambda: True)
    await probes.close()

    manager_factory.assert_called_once_with("postgresql://runtime")
    manager.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_runtime_settings_probe_stores_loaded_settings() -> None:
    from tests.settings_factory import make_test_settings

    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    settings = make_test_settings()
    loader = AsyncMock(return_value=settings)
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._database_url = "postgresql://runtime"
    probes._settings_loader = loader
    probes._settings = None

    report = await probes.check_runtime_settings()

    assert report is None
    assert probes._settings is settings
    loader.assert_awaited_once_with("postgresql://runtime")


@pytest.mark.asyncio
async def test_runtime_settings_probe_maps_loader_failure_to_safe_report() -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._database_url = "postgresql://runtime"
    probes._settings_loader = AsyncMock(side_effect=RuntimeError("secret settings detail"))
    probes._settings = None

    report = await probes.check_runtime_settings()

    assert report is not None
    assert report.kind.value == "configuration"
    assert report.origin.value == "unexpected"
    assert report.exception_type == "RuntimeError"


@pytest.mark.asyncio
async def test_runtime_database_probe_reports_connection_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probes = _diagnostic_probes()
    check_connection = AsyncMock(return_value=False)
    monkeypatch.setattr(probes, "_db_manager_check_connection", check_connection)

    report = await probes.check_runtime_database()

    assert report is not None
    assert report.kind.value == "database_connection"
    assert report.error_code.value == "error.database.connectionError"
    check_connection.assert_awaited_once()


@pytest.mark.asyncio
async def test_runtime_database_probe_maps_connection_exception_to_safe_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probes = _diagnostic_probes()
    monkeypatch.setattr(
        probes,
        "_db_manager_check_connection",
        AsyncMock(side_effect=RuntimeError("driver secret")),
    )

    report = await probes.check_runtime_database()

    assert report is not None
    assert report.kind.value == "database_connection"
    assert report.origin.value == "unexpected"
    assert report.exception_type == "RuntimeError"


@pytest.mark.asyncio
async def test_runtime_database_probe_returns_none_when_connection_is_ready(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probes = _diagnostic_probes()
    check_connection = AsyncMock(return_value=True)
    monkeypatch.setattr(probes, "_db_manager_check_connection", check_connection)

    assert await probes.check_runtime_database() is None
    check_connection.assert_awaited_once()


@pytest.mark.asyncio
async def test_database_connection_probe_uses_read_only_connection_without_settings() -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._settings = None
    connection = AsyncMock()
    context = AsyncMock()
    context.__aenter__.return_value = connection
    manager = MagicMock()
    manager.engine.connect.return_value = context
    probes._db_manager = manager

    assert await probes._db_manager_check_connection() is True
    connection.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_database_connection_probe_uses_provisioning_manager_with_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tests.settings_factory import make_test_settings

    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._settings = make_test_settings()
    manager = MagicMock()
    provisioning = MagicMock()
    provisioning.check_database_connection = AsyncMock(return_value=True)
    import filomesa.infrastructure.database.provisioning as provisioning_module

    factory = MagicMock(return_value=provisioning)
    monkeypatch.setattr(provisioning_module, "create_database_provisioning_manager", factory)
    probes._db_manager = manager

    assert await probes._db_manager_check_connection() is True
    factory.assert_called_once_with(manager, probes._settings)
    provisioning.check_database_connection.assert_awaited_once()


@pytest.mark.asyncio
async def test_storage_probe_returns_none_without_runtime_settings() -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._settings = None

    assert await probes.check_storage() is None


@pytest.mark.asyncio
async def test_storage_probe_returns_none_when_storage_is_healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    probes = _diagnostic_probes()
    monkeypatch.setattr(
        "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
        AsyncMock(return_value=True),
    )

    assert await probes.check_storage() is None


@pytest.mark.asyncio
async def test_storage_probe_reports_unhealthy_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    probes = _diagnostic_probes()
    monkeypatch.setattr(
        "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
        AsyncMock(return_value=False),
    )

    report = await probes.check_storage()

    assert report is not None
    assert report.kind.value == "storage"
    assert report.error_code.value == "error.media.storageError"


@pytest.mark.asyncio
async def test_storage_probe_maps_health_exception_to_safe_report(monkeypatch: pytest.MonkeyPatch) -> None:
    probes = _diagnostic_probes()
    monkeypatch.setattr(
        "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
        AsyncMock(side_effect=RuntimeError("storage secret")),
    )

    report = await probes.check_storage()

    assert report is not None
    assert report.kind.value == "storage"
    assert report.origin.value == "unexpected"


@pytest.mark.asyncio
async def test_database_contract_returns_installation_failure_before_permission_probe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    current = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="head",
        current_revisions=("head",),
    )
    provisioning = MagicMock()
    provisioning.check_schema = AsyncMock(return_value=SchemaDrift())
    provisioning.check_installation_state = AsyncMock(return_value=None)
    monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(return_value=current))
    monkeypatch.setattr(module, "create_database_provisioning_manager", MagicMock(return_value=provisioning))
    permissions = AsyncMock()
    monkeypatch.setattr(module, "check_runtime_database_permissions_for_manager", permissions)

    report = await probes.check_database_contract()

    assert report is not None
    assert report.kind.value == "database_installation"
    permissions.assert_not_awaited()

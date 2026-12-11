"""Acceptance contract for the mutation-free startup diagnostic collector."""

from collections.abc import Awaitable, Callable
from datetime import datetime
from importlib import import_module
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.installation import InstallationState, InstallationStatus
from filomesa.infrastructure.database.migrations import DatabaseMigrationState, MigrationHeadStatus
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    RuntimeWriteEpochReadiness,
    RuntimeWriteEpochReadinessStatus,
)
from filomesa.infrastructure.database.schema_verification import SchemaDrift


def _completed_installation_state() -> InstallationState:
    return InstallationState(
        status=InstallationStatus.COMPLETED,
        created_at=datetime.now(),
        completed_at=datetime.now(),
    )


_EXPECTED_READ_ONLY_PROBES = (
    "runtime_settings",
    "runtime_database",
    "database_contract",
    "storage",
    "provider_configuration",
    "recovery_wiring",
)


class _ReadOnlyProbeFake:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def check_runtime_settings(self) -> None:
        self.calls.append("runtime_settings")

    async def check_runtime_database(self) -> None:
        self.calls.append("runtime_database")

    async def check_database_contract(self) -> None:
        self.calls.append("database_contract")

    async def check_storage(self) -> None:
        self.calls.append("storage")

    async def check_provider_configuration(self) -> None:
        self.calls.append("provider_configuration")

    async def check_recovery_wiring(self) -> None:
        self.calls.append("recovery_wiring")

    def __getattr__(self, name: str) -> Callable[..., Awaitable[None]]:
        async def _forbidden(*args: Any, **kwargs: Any) -> None:
            del args, kwargs
            raise AssertionError(f"diagnostic collector attempted forbidden operation: {name}")

        return _forbidden


@pytest.mark.asyncio
async def test_diagnostic_collector_uses_only_the_read_only_probe_surface() -> None:
    probes = _ReadOnlyProbeFake()
    module: Any = import_module("filomesa.infrastructure.server.startup_diagnostics")

    reports = await module.collect_startup_diagnostics(probes)

    assert probes.calls == list(_EXPECTED_READ_ONLY_PROBES)
    assert reports == ()


@pytest.mark.asyncio
async def test_diagnostic_collector_preserves_failures_in_probe_order() -> None:
    probes: Any = _ReadOnlyProbeFake()
    first_failure = object()
    second_failure = object()
    probes.check_runtime_database = AsyncMock(return_value=first_failure)
    probes.check_provider_configuration = AsyncMock(return_value=second_failure)
    module: Any = import_module("filomesa.infrastructure.server.startup_diagnostics")

    reports = await module.collect_startup_diagnostics(probes)

    assert reports == (first_failure, second_failure)
    assert probes.calls == [
        "runtime_settings",
        "database_contract",
        "storage",
        "recovery_wiring",
    ]


def _diagnostic_probes() -> Any:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    from tests.settings_factory import make_test_settings

    probes._settings = make_test_settings()
    probes._db_manager = MagicMock()
    probes._recovery_wiring_checker = lambda: True
    return probes


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("probe_name", "failure_kind", "check_id"),
    (
        ("migration", "database_migration", "database_migration"),
        ("schema", "database_schema", "database_schema"),
        ("permission", "database_permission", "database_permission"),
        ("epoch", "runtime_write_epoch", "runtime_write_epoch"),
    ),
)
async def test_database_contract_preserves_failing_probe_kind(
    monkeypatch: pytest.MonkeyPatch,
    probe_name: str,
    failure_kind: str,
    check_id: str,
) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    failure = AppException(DatabaseErrorCode.QUERY_ERROR, "raw database detail")
    current = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="head",
        current_revisions=("head",),
    )

    if probe_name == "migration":
        monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(side_effect=failure))
    else:
        monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(return_value=current))
        provisioning = MagicMock()
        provisioning.check_schema = AsyncMock(return_value=SchemaDrift())
        provisioning.check_installation_state = AsyncMock(return_value=_completed_installation_state())
        monkeypatch.setattr(module, "create_database_provisioning_manager", MagicMock(return_value=provisioning))
        if probe_name == "schema":
            provisioning.check_schema = AsyncMock(side_effect=failure)
        elif probe_name == "permission":
            monkeypatch.setattr(
                module,
                "check_runtime_database_permissions_for_manager",
                AsyncMock(side_effect=failure),
            )
        else:
            monkeypatch.setattr(
                module,
                "check_runtime_database_permissions_for_manager",
                AsyncMock(return_value=MagicMock(is_ready=True)),
            )
            monkeypatch.setattr(
                module,
                "check_runtime_write_epoch_readiness_for_manager",
                AsyncMock(side_effect=failure),
            )

    report = await probes.check_database_contract()

    assert report is not None
    assert report.kind.value == failure_kind
    assert report.check_id.value == check_id
    assert report.error_code is DatabaseErrorCode.QUERY_ERROR
    assert report.origin.value == "expected"


@pytest.mark.asyncio
async def test_database_contract_returns_none_without_runtime_settings() -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._settings = None

    assert await probes.check_database_contract() is None


@pytest.mark.asyncio
async def test_database_contract_reports_migration_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    state = DatabaseMigrationState(
        status=MigrationHeadStatus.KNOWN_OLDER,
        expected_head="head",
        current_revisions=("older",),
    )
    monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(return_value=state))

    report = await probes.check_database_contract()

    assert report is not None
    assert report.kind.value == "database_migration"
    assert report.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED


@pytest.mark.asyncio
async def test_database_contract_reports_schema_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    current = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="head",
        current_revisions=("head",),
    )
    provisioning = MagicMock()
    provisioning.check_schema = AsyncMock(return_value=SchemaDrift(missing_tables=["runtime_write_epochs"]))
    monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(return_value=current))
    monkeypatch.setattr(module, "create_database_provisioning_manager", MagicMock(return_value=provisioning))

    report = await probes.check_database_contract()

    assert report is not None
    assert report.kind.value == "database_schema"
    assert report.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED


@pytest.mark.asyncio
async def test_database_contract_reports_permission_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    current = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="head",
        current_revisions=("head",),
    )
    provisioning = MagicMock()
    provisioning.check_schema = AsyncMock(return_value=SchemaDrift())
    provisioning.check_installation_state = AsyncMock(return_value=_completed_installation_state())
    monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(return_value=current))
    monkeypatch.setattr(module, "create_database_provisioning_manager", MagicMock(return_value=provisioning))
    monkeypatch.setattr(
        module,
        "check_runtime_database_permissions_for_manager",
        AsyncMock(return_value=MagicMock(is_ready=False)),
    )

    report = await probes.check_database_contract()

    assert report is not None
    assert report.kind.value == "database_permission"
    assert report.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED


@pytest.mark.asyncio
async def test_database_contract_reports_runtime_write_epoch_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    current = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="head",
        current_revisions=("head",),
    )
    provisioning = MagicMock()
    provisioning.check_schema = AsyncMock(return_value=SchemaDrift())
    provisioning.check_installation_state = AsyncMock(return_value=_completed_installation_state())
    monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(return_value=current))
    monkeypatch.setattr(module, "create_database_provisioning_manager", MagicMock(return_value=provisioning))
    monkeypatch.setattr(
        module,
        "check_runtime_database_permissions_for_manager",
        AsyncMock(return_value=MagicMock(is_ready=True)),
    )
    monkeypatch.setattr(
        module,
        "check_runtime_write_epoch_readiness_for_manager",
        AsyncMock(
            return_value=RuntimeWriteEpochReadiness(
                status=RuntimeWriteEpochReadinessStatus.MISMATCH,
                active_epoch_id=None,
                release_identity=None,
                release_generation=None,
            )
        ),
    )

    report = await probes.check_database_contract()

    assert report is not None
    assert report.kind.value == "runtime_write_epoch"
    assert report.error_code is DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED


@pytest.mark.asyncio
async def test_database_contract_returns_none_when_all_checks_are_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    current = DatabaseMigrationState(
        status=MigrationHeadStatus.CURRENT,
        expected_head="head",
        current_revisions=("head",),
    )
    provisioning = MagicMock()
    provisioning.check_schema = AsyncMock(return_value=SchemaDrift())
    provisioning.check_installation_state = AsyncMock(return_value=_completed_installation_state())
    monkeypatch.setattr(module, "check_runtime_database_migration_head", AsyncMock(return_value=current))
    monkeypatch.setattr(module, "create_database_provisioning_manager", MagicMock(return_value=provisioning))
    monkeypatch.setattr(
        module,
        "check_runtime_database_permissions_for_manager",
        AsyncMock(return_value=MagicMock(is_ready=True)),
    )
    monkeypatch.setattr(
        module,
        "check_runtime_write_epoch_readiness_for_manager",
        AsyncMock(
            return_value=RuntimeWriteEpochReadiness(
                status=RuntimeWriteEpochReadinessStatus.MATCH,
                active_epoch_id=None,
                release_identity=None,
                release_generation=None,
            )
        ),
    )

    assert await probes.check_database_contract() is None


@pytest.mark.asyncio
async def test_storage_probe_returns_none_without_runtime_settings() -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._settings = None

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
async def test_storage_probe_returns_none_when_storage_is_healthy(monkeypatch: pytest.MonkeyPatch) -> None:
    probes = _diagnostic_probes()
    monkeypatch.setattr(
        "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
        AsyncMock(return_value=True),
    )

    assert await probes.check_storage() is None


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
async def test_provider_configuration_probe_maps_database_failure_to_safe_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    session = AsyncMock()
    session.__aenter__.return_value = session
    session.execute = AsyncMock(side_effect=RuntimeError("database secret"))
    monkeypatch.setattr(module, "AsyncSession", MagicMock(return_value=session))

    report = await probes.check_provider_configuration()

    assert report is not None
    assert report.kind.value == "provider_configuration"
    assert report.origin.value == "unexpected"


@pytest.mark.asyncio
async def test_provider_configuration_probe_accepts_a_single_active_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    row = MagicMock(is_active=True)
    result = MagicMock()
    result.scalars.return_value.all.return_value = [row]
    session = AsyncMock()
    session.__aenter__.return_value = session
    session.execute.return_value = result
    monkeypatch.setattr(module, "AsyncSession", MagicMock(return_value=session))
    monkeypatch.setattr(module, "validate_provider_config", MagicMock())

    assert await probes.check_provider_configuration() is None


@pytest.mark.asyncio
async def test_provider_configuration_probe_accepts_a_valid_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    row = MagicMock(is_active=True)
    result = MagicMock()
    result.scalars.return_value.all.return_value = [row]
    session = AsyncMock()
    session.__aenter__.return_value = session
    session.execute.return_value = result
    validate = MagicMock()
    monkeypatch.setattr(module, "AsyncSession", MagicMock(return_value=session))
    monkeypatch.setattr(module, "validate_provider_config", validate)

    assert await probes.check_provider_configuration() is None
    validate.assert_called_once_with(row)


@pytest.mark.asyncio
async def test_provider_configuration_rejects_unsupported_type_without_network_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = _diagnostic_probes()
    row = MagicMock(
        id="local",
        name="Local",
        provider_type="unsupported",
        base_url="http://provider.invalid/v1",
        model_management_url=None,
        timeout_seconds=30,
        stream_first_token_timeout_seconds=60,
        stream_inter_chunk_timeout_seconds=30,
        is_active=True,
        created_at=None,
        updated_at=None,
    )
    result = MagicMock()
    result.scalars.return_value.all.return_value = [row]
    session = AsyncMock()
    session.execute.return_value = result
    session.__aenter__.return_value = session
    monkeypatch.setattr(module, "AsyncSession", MagicMock(return_value=session))

    report = await probes.check_provider_configuration()

    assert report is not None
    assert report.kind.value == "provider_configuration"
    assert report.error_code.value == "error.server.configurationError"
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_recovery_wiring_probe_is_static_and_does_not_run_sweep() -> None:
    report = await _diagnostic_probes().check_recovery_wiring()

    assert report is None


@pytest.mark.asyncio
async def test_recovery_wiring_probe_reports_non_callable_composition() -> None:
    probes = _diagnostic_probes()
    probes._recovery_wiring_checker = lambda: False

    report = await probes.check_recovery_wiring()

    assert report is not None
    assert report.kind.value == "recovery"
    assert report.origin.value == "unexpected"
    assert report.exception_type == "AppException"


def test_server_diagnose_is_an_additive_database_backed_cli_command() -> None:
    from filomesa.presentation.cli.main import CLI

    args = CLI().create_parser().parse_args(["server", "diagnose"])

    assert args.command == "server"
    assert args.server_command == "diagnose"
    assert args.requires_database is True
    assert callable(args.func)

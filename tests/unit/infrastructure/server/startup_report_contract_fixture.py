"""Independent expected values for the startup failure report contract."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import (
    DatabaseErrorCode,
    ErrorCode,
    MediaErrorCode,
    ProviderErrorCode,
    ServerErrorCode,
)


class ExpectedRemediationStep(BaseModel):
    model_config = ConfigDict(frozen=True)

    action: str
    conditions: tuple[str, ...] = ()


class ExpectedStartupReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    scenario_key: str
    kind: str
    origin: str
    disposition: str
    role: str
    code: ErrorCode
    message_key: str
    details: tuple[tuple[str, str], ...]
    actions: tuple[ExpectedRemediationStep, ...]
    diagnostic_token: UUID | None = None
    expected_exception_type: str | None = None


EXPECTED_FAILURE_KINDS = frozenset(
    {
        "bind",
        "catalog_restore",
        "cleanup",
        "configuration",
        "cookie_security",
        "database_connection",
        "database_installation",
        "database_migration",
        "database_permission",
        "database_schema",
        "internal",
        "lifecycle",
        "maintenance",
        "provider_configuration",
        "provider_active",
        "recovery",
        "runtime_write_epoch",
        "storage",
    }
)

EXPECTED_FAILURE_ORIGINS = frozenset({"expected", "unexpected"})
EXPECTED_STARTUP_DISPOSITIONS = frozenset({"fatal", "degraded"})
EXPECTED_REPORT_ROLES = frozenset({"primary", "secondary"})
EXPECTED_REMEDIATION_ACTIONS = frozenset(
    {
        "apply_database_upgrade",
        "change_bind_address",
        "check_configuration",
        "check_provider_configuration",
        "check_recovery_configuration",
        "check_storage_configuration",
        "fix_cookie_security",
        "inspect_diagnostic",
        "plan_database_upgrade",
        "recreate_disposable_database",
        "repair_database_artifacts",
        "retry_startup",
        "run_backend_diagnosis",
        "run_database_checks",
        "run_ordered_cutover",
        "run_runtime_write_check",
        "stop_application_writers",
        "verify_database_release",
        "verify_runtime_database",
    }
)
EXPECTED_ACTION_CONDITIONS = frozenset(
    {
        "disposable_database_only",
        "local_development_only",
        "production_only",
        "provisioning_authority_required",
        "retained_database_only",
        "writers_quiesced_required",
    }
)


EXPECTED_SCENARIOS_BY_KIND: dict[str, tuple[str, ...]] = {
    "configuration": ("CLI-ENV-001", "CLI-CONFIG-001", "CLI-CONFIG-002", "STARTUP-AUTH-001"),
    "cookie_security": ("CLI-COOKIE-001",),
    "database_installation": ("STARTUP-DB-001",),
    "database_connection": ("STARTUP-DB-002",),
    "database_migration": ("STARTUP-MIGRATION-001",),
    "database_schema": ("STARTUP-SCHEMA-001",),
    "database_permission": ("STARTUP-PERMISSION-001",),
    "runtime_write_epoch": (
        "CLI-EPOCH-001",
        "CLI-EPOCH-002",
        "CLI-EPOCH-003",
        "STARTUP-EPOCH-001",
        "STARTUP-EPOCH-002",
        "STARTUP-EPOCH-003",
    ),
    "storage": ("STARTUP-STORAGE-001", "STARTUP-STORAGE-002"),
    "provider_configuration": ("STARTUP-PROVIDER-001", "STARTUP-PROVIDER-002"),
    "provider_active": ("STARTUP-PROVIDER-003",),
    "recovery": ("STARTUP-RECOVERY-001", "STARTUP-RECOVERY-002", "STARTUP-RECOVERY-003"),
    "bind": ("BIND-STANDARD-001", "BIND-RELOAD-001"),
    "lifecycle": (
        "CLI-FACTORY-001",
        "STARTUP-LIFECYCLE-BOOTSTRAP-001",
        "STARTUP-POSTADMISSION-001",
        "STARTUP-SUPERVISOR-001",
    ),
    "catalog_restore": ("DEGRADED-CATALOG-SETTINGS-001", "DEGRADED-CATALOG-CACHE-001"),
    "maintenance": ("DEGRADED-MAINTENANCE-001", "DEGRADED-MAINTENANCE-002"),
    "cleanup": ("CLEANUP-SECONDARY-001", "CLEANUP-LOG-ONLY-001", "CLEANUP-UNHANDLED-001"),
    "internal": ("STARTUP-INTERNAL-001",),
}

RELOAD_TRANSPORT_SCENARIO_ID = "RELOAD-WORKER-001"

_DIAGNOSTIC_TOKEN = UUID("12345678-1234-5678-1234-567812345678")

EXPECTED_REPORTS = (
    ExpectedStartupReport(
        scenario_key="CLI-CONFIG-001",
        kind="configuration",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=ServerErrorCode.CONFIGURATION_ERROR,
        message_key="configuration",
        details=(("environment_class", "retained"),),
        actions=(
            ExpectedRemediationStep(action="check_configuration"),
            ExpectedRemediationStep(action="retry_startup"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="CLI-COOKIE-001",
        kind="cookie_security",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=ServerErrorCode.CONFIGURATION_ERROR,
        message_key="cookie_security",
        details=(),
        actions=(
            ExpectedRemediationStep(action="fix_cookie_security"),
            ExpectedRemediationStep(action="retry_startup", conditions=("local_development_only",)),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-DB-001",
        kind="database_installation",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=DatabaseErrorCode.INSTALLATION_INCOMPLETE,
        message_key="database_installation",
        details=(("installation_status", "missing"),),
        actions=(
            ExpectedRemediationStep(action="run_database_checks"),
            ExpectedRemediationStep(action="retry_startup"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-DB-002",
        kind="database_connection",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=DatabaseErrorCode.CONNECTION_ERROR,
        message_key="database_connection",
        details=(("database_role", "runtime"),),
        actions=(ExpectedRemediationStep(action="verify_runtime_database"),),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-MIGRATION-001",
        kind="database_migration",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
        message_key="database_migration",
        details=(("migration_status", "known_older"), ("expected_revision", "head"), ("actual_revision", "older")),
        actions=(
            ExpectedRemediationStep(action="plan_database_upgrade"),
            ExpectedRemediationStep(action="stop_application_writers"),
            ExpectedRemediationStep(
                action="apply_database_upgrade",
                conditions=("provisioning_authority_required", "writers_quiesced_required"),
            ),
            ExpectedRemediationStep(action="run_database_checks"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-SCHEMA-001",
        kind="database_schema",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
        message_key="database_schema",
        details=(("artifact_category", "metadata"),),
        actions=(
            ExpectedRemediationStep(action="verify_database_release"),
            ExpectedRemediationStep(action="run_database_checks"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-PERMISSION-001",
        kind="database_permission",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
        message_key="database_permission",
        details=(("database_role", "runtime"),),
        actions=(
            ExpectedRemediationStep(
                action="repair_database_artifacts",
                conditions=("provisioning_authority_required", "writers_quiesced_required"),
            ),
            ExpectedRemediationStep(action="run_database_checks"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-EPOCH-002",
        kind="runtime_write_epoch",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
        message_key="runtime_write_epoch",
        details=(("runtime_write_status", "missing"),),
        actions=(
            ExpectedRemediationStep(action="run_runtime_write_check"),
            ExpectedRemediationStep(action="run_ordered_cutover", conditions=("production_only",)),
            ExpectedRemediationStep(
                action="recreate_disposable_database",
                conditions=("local_development_only", "disposable_database_only"),
            ),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-STORAGE-001",
        kind="storage",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=MediaErrorCode.STORAGE_ERROR,
        message_key="storage",
        details=(("service", "object_storage"),),
        actions=(
            ExpectedRemediationStep(action="check_storage_configuration"),
            ExpectedRemediationStep(action="retry_startup"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-PROVIDER-002",
        kind="provider_configuration",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=ServerErrorCode.CONFIGURATION_ERROR,
        message_key="provider_configuration",
        details=(),
        actions=(
            ExpectedRemediationStep(action="check_provider_configuration"),
            ExpectedRemediationStep(action="retry_startup"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-PROVIDER-003",
        kind="provider_active",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=ProviderErrorCode.NO_ACTIVE_PROVIDER,
        message_key="provider_active",
        details=(),
        actions=(ExpectedRemediationStep(action="check_provider_configuration"),),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-RECOVERY-001",
        kind="recovery",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=ServerErrorCode.INTERNAL_ERROR,
        message_key="recovery",
        details=(("service", "mandatory_recovery"),),
        actions=(
            ExpectedRemediationStep(action="check_recovery_configuration"),
            ExpectedRemediationStep(action="retry_startup"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="BIND-STANDARD-001",
        kind="bind",
        origin="expected",
        disposition="fatal",
        role="primary",
        code=ServerErrorCode.CONFIGURATION_ERROR,
        message_key="bind",
        details=(),
        actions=(
            ExpectedRemediationStep(action="change_bind_address"),
            ExpectedRemediationStep(action="retry_startup"),
        ),
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-LIFECYCLE-BOOTSTRAP-001",
        kind="lifecycle",
        origin="unexpected",
        disposition="fatal",
        role="primary",
        code=ServerErrorCode.INTERNAL_ERROR,
        message_key="unexpected_failure",
        details=(("service", "startup_lifecycle"),),
        actions=(ExpectedRemediationStep(action="inspect_diagnostic"),),
        diagnostic_token=_DIAGNOSTIC_TOKEN,
        expected_exception_type="RuntimeError",
    ),
    ExpectedStartupReport(
        scenario_key="DEGRADED-CATALOG-CACHE-001",
        kind="catalog_restore",
        origin="unexpected",
        disposition="degraded",
        role="primary",
        code=ServerErrorCode.INTERNAL_ERROR,
        message_key="catalog_restore",
        details=(("service", "catalog_cache"),),
        actions=(ExpectedRemediationStep(action="inspect_diagnostic"),),
        diagnostic_token=_DIAGNOSTIC_TOKEN,
        expected_exception_type="RuntimeError",
    ),
    ExpectedStartupReport(
        scenario_key="DEGRADED-MAINTENANCE-001",
        kind="maintenance",
        origin="expected",
        disposition="degraded",
        role="primary",
        code=ServerErrorCode.INTERNAL_ERROR,
        message_key="maintenance",
        details=(("service", "maintenance_scheduler"),),
        actions=(ExpectedRemediationStep(action="check_configuration"),),
    ),
    ExpectedStartupReport(
        scenario_key="CLEANUP-SECONDARY-001",
        kind="cleanup",
        origin="unexpected",
        disposition="fatal",
        role="secondary",
        code=ServerErrorCode.INTERNAL_ERROR,
        message_key="cleanup",
        details=(("service", "database"),),
        actions=(ExpectedRemediationStep(action="inspect_diagnostic"),),
        diagnostic_token=_DIAGNOSTIC_TOKEN,
        expected_exception_type="RuntimeError",
    ),
    ExpectedStartupReport(
        scenario_key="STARTUP-INTERNAL-001",
        kind="internal",
        origin="unexpected",
        disposition="fatal",
        role="primary",
        code=ServerErrorCode.INTERNAL_ERROR,
        message_key="unexpected_failure",
        details=(("service", "startup_internal"),),
        actions=(ExpectedRemediationStep(action="inspect_diagnostic"),),
        diagnostic_token=_DIAGNOSTIC_TOKEN,
        expected_exception_type="RuntimeError",
    ),
)


UNSAFE_OUTPUT_SENTINELS = (
    "runtime-secret-must-not-be-printed",
    "SELECT secret_value FROM system_config",
    "Traceback (most recent call last)",
    "postgresql+asyncpg://runtime-user:runtime-secret",
)

EXPECTED_UNEXPECTED_OUTPUT_MARKERS = ("Backend startup failed", "Diagnostic ID")
EXPECTED_MIGRATION_OUTPUT_MARKERS = (
    "Backend startup failed",
    "task db:upgrade -- plan",
    "task db:upgrade -- apply --confirm-quiesced",
    "task db:check",
)

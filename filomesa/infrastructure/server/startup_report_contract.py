"""Closed vocabularies used by the internal startup report contract."""

from enum import StrEnum


class StartupFailureKind(StrEnum):
    """Closed cause vocabulary for startup checks."""

    BIND = "bind"
    CATALOG_RESTORE = "catalog_restore"
    CLEANUP = "cleanup"
    CONFIGURATION = "configuration"
    COOKIE_SECURITY = "cookie_security"
    DATABASE_CONNECTION = "database_connection"
    DATABASE_INSTALLATION = "database_installation"
    DATABASE_MIGRATION = "database_migration"
    DATABASE_PERMISSION = "database_permission"
    DATABASE_SCHEMA = "database_schema"
    INTERNAL = "internal"
    LIFECYCLE = "lifecycle"
    MAINTENANCE = "maintenance"
    PROVIDER_CONFIGURATION = "provider_configuration"
    PROVIDER_ACTIVE = "provider_active"
    RECOVERY = "recovery"
    RUNTIME_WRITE_EPOCH = "runtime_write_epoch"
    STORAGE = "storage"


class StartupFailureOrigin(StrEnum):
    """Whether the failure has a known operator meaning."""

    EXPECTED = "expected"
    UNEXPECTED = "unexpected"


class StartupDisposition(StrEnum):
    """Whether startup admission is affected."""

    FATAL = "fatal"
    DEGRADED = "degraded"


class StartupReportRole(StrEnum):
    """The report's priority within one startup attempt."""

    PRIMARY = "primary"
    SECONDARY = "secondary"


class StartupMessageKey(StrEnum):
    """Closed keys consumed by presentation renderers."""

    BIND = "bind"
    CATALOG_RESTORE = "catalog_restore"
    CLEANUP = "cleanup"
    CONFIGURATION = "configuration"
    COOKIE_SECURITY = "cookie_security"
    DATABASE_CONNECTION = "database_connection"
    DATABASE_INSTALLATION = "database_installation"
    DATABASE_MIGRATION = "database_migration"
    DATABASE_PERMISSION = "database_permission"
    DATABASE_SCHEMA = "database_schema"
    MAINTENANCE = "maintenance"
    PROVIDER_CONFIGURATION = "provider_configuration"
    PROVIDER_ACTIVE = "provider_active"
    RECOVERY = "recovery"
    RUNTIME_WRITE_EPOCH = "runtime_write_epoch"
    STORAGE = "storage"
    UNEXPECTED_FAILURE = "unexpected_failure"


class StartupDetailKey(StrEnum):
    """Safe, non-secret detail keys allowed in an operator report."""

    ACTUAL_REVISION = "actual_revision"
    ARTIFACT_CATEGORY = "artifact_category"
    COOKIE_SAME_SITE = "cookie_same_site"
    COOKIE_SECURE = "cookie_secure"
    DATABASE_ROLE = "database_role"
    ENVIRONMENT_CLASS = "environment_class"
    EXPECTED_REVISION = "expected_revision"
    INSTALLATION_STATUS = "installation_status"
    MIGRATION_STATUS = "migration_status"
    RUNTIME_WRITE_STATUS = "runtime_write_status"
    SERVICE = "service"


class StartupRemediationAction(StrEnum):
    """Closed remediation actions rendered by the presentation layer."""

    APPLY_DATABASE_UPGRADE = "apply_database_upgrade"
    CHANGE_BIND_ADDRESS = "change_bind_address"
    CHECK_CONFIGURATION = "check_configuration"
    CHECK_PROVIDER_CONFIGURATION = "check_provider_configuration"
    CHECK_RECOVERY_CONFIGURATION = "check_recovery_configuration"
    CHECK_STORAGE_CONFIGURATION = "check_storage_configuration"
    FIX_COOKIE_SECURITY = "fix_cookie_security"
    INSPECT_DIAGNOSTIC = "inspect_diagnostic"
    PLAN_DATABASE_UPGRADE = "plan_database_upgrade"
    RECREATE_DISPOSABLE_DATABASE = "recreate_disposable_database"
    REPAIR_DATABASE_ARTIFACTS = "repair_database_artifacts"
    RETRY_STARTUP = "retry_startup"
    RUN_BACKEND_DIAGNOSIS = "run_backend_diagnosis"
    RUN_DATABASE_CHECKS = "run_database_checks"
    RUN_ORDERED_CUTOVER = "run_ordered_cutover"
    RUN_RUNTIME_WRITE_CHECK = "run_runtime_write_check"
    STOP_APPLICATION_WRITERS = "stop_application_writers"
    VERIFY_DATABASE_RELEASE = "verify_database_release"
    VERIFY_RUNTIME_DATABASE = "verify_runtime_database"


class StartupActionCondition(StrEnum):
    """Closed safety conditions attached to remediation actions."""

    DISPOSABLE_DATABASE_ONLY = "disposable_database_only"
    LOCAL_DEVELOPMENT_ONLY = "local_development_only"
    PRODUCTION_ONLY = "production_only"
    PROVISIONING_AUTHORITY_REQUIRED = "provisioning_authority_required"
    RETAINED_DATABASE_ONLY = "retained_database_only"
    WRITERS_QUIESCED_REQUIRED = "writers_quiesced_required"


class StartupCheckId(StrEnum):
    """Closed check identities used by safe logs."""

    BIND = "bind"
    CATALOG_RESTORE = "catalog_restore"
    CLEANUP = "cleanup"
    CONFIGURATION = "configuration"
    COOKIE_SECURITY = "cookie_security"
    DATABASE_CONNECTION = "database_connection"
    DATABASE_INSTALLATION = "database_installation"
    DATABASE_MIGRATION = "database_migration"
    DATABASE_PERMISSION = "database_permission"
    DATABASE_SCHEMA = "database_schema"
    INTERNAL = "internal"
    LIFECYCLE = "lifecycle"
    MAINTENANCE = "maintenance"
    PROVIDER_CONFIGURATION = "provider_configuration"
    PROVIDER_ACTIVE = "provider_active"
    RECOVERY = "recovery"
    RUNTIME_WRITE_EPOCH = "runtime_write_epoch"
    STORAGE = "storage"

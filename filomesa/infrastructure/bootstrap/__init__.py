"""Deployment bootstrap artifacts and their file contracts."""

# lint: compat-export-ok - stable deployment bootstrap public API
from filomesa.infrastructure.bootstrap.compose_secrets import materialize_compose_secrets
from filomesa.infrastructure.bootstrap.secret_bundle import (
    DEFAULT_OPERATOR_DATABASE_LOGIN,
    DEFAULT_RUNTIME_DATABASE_LOGIN,
    SECRET_BUNDLE_VERSION,
    RuntimeDatabaseCredential,
    SecretBundle,
    SecretBundleFile,
    SecretBundleScope,
    ensure_secret_bundle,
    read_runtime_database_credential,
)

__all__ = [
    "DEFAULT_OPERATOR_DATABASE_LOGIN",
    "DEFAULT_RUNTIME_DATABASE_LOGIN",
    "SECRET_BUNDLE_VERSION",
    "RuntimeDatabaseCredential",
    "SecretBundle",
    "SecretBundleFile",
    "SecretBundleScope",
    "ensure_secret_bundle",
    "materialize_compose_secrets",
    "read_runtime_database_credential",
]

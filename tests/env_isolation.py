"""Environment isolation policy for Python test runner processes.

Python test entrypoints must not inherit host-provided `FILOMESA_` application
configuration (the prefix backing `EnvironmentSettings` and
`DatabaseBootstrapSettings`, see `filomesa/infrastructure/config/`). Individual
tests set the app-config values they need through `monkeypatch` or fixtures;
letting host state leak in lets an operator's shell or dev-container config
silently change test behavior or config-error branches.

A small allowlist of test-infrastructure inputs is exempt: these are values the
test runner itself needs before any fixture can run (test database
provisioning URLs) or values an E2E/subprocess launcher passes deliberately to
a spawned application process (not to the collecting pytest process). See
`docs/backend/testing.md` for the policy this module enforces.
"""

from __future__ import annotations

APP_CONFIG_ENV_PREFIX = "FILOMESA_"

# Test-infrastructure inputs a Python test runner process is allowed to read
# from the host/CI environment. Everything else starting with
# APP_CONFIG_ENV_PREFIX is stripped before test collection begins.
ALLOWED_TEST_INFRASTRUCTURE_ENV_VARS = frozenset(
    {
        # Test database bootstrap overrides (tests/database_bootstrap_urls.py).
        "FILOMESA_DATABASE_PROVISIONING_URL",
        "FILOMESA_TEST_DATABASE_URL",
        "FILOMESA_E2E_DATABASE_URL",
        "FILOMESA_SUBPROCESS_E2E_DATABASE_URL",
        # SeaweedFS storage integration test target overrides (deliberately
        # distinct from the app-config FILOMESA_STORAGE__* names so a host's
        # own application configuration can never silently redirect these
        # tests; see tests/integration/storage/*.py).
        "FILOMESA_STORAGE_TEST_ENDPOINT_URL",
        "FILOMESA_STORAGE_TEST_BUCKET",
        "FILOMESA_STORAGE_TEST_ACCESS_KEY_ID",
        "FILOMESA_STORAGE_TEST_SECRET_ACCESS_KEY",
    }
)


def blocked_app_config_env_vars(env_vars: dict[str, str]) -> list[str]:
    """Return the app-config env var names that must not reach a test process.

    `env_vars` is typically `os.environ`, passed explicitly to keep this
    function testable without patching global state.
    """
    return sorted(
        name
        for name in env_vars
        if name.startswith(APP_CONFIG_ENV_PREFIX) and name not in ALLOWED_TEST_INFRASTRUCTURE_ENV_VARS
    )

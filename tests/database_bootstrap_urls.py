"""Test database provisioning URL selection after the runtime/provisioning split."""

from __future__ import annotations

from collections.abc import Mapping

from sqlalchemy.engine import make_url

DATABASE_PROVISIONING_URL_ENV = "FILOMESA_DATABASE_PROVISIONING_URL"
DATABASE_RUNTIME_URL_ENV = "FILOMESA_DATABASE_URL"


def select_test_database_provisioning_url(
    *,
    env: Mapping[str, str],
    explicit_env: str,
    default_url: str,
) -> str:
    """Choose the provisioning-capable base URL for test database bootstrap.

    Test-specific overrides win first, then the shared provisioning URL, then the
    local default. The runtime server URL is never a provisioning fallback.
    """
    explicit_url = env.get(explicit_env)
    if explicit_url:
        return require_provisioning_database_url(explicit_url, source_name=explicit_env)

    provisioning_url = env.get(DATABASE_PROVISIONING_URL_ENV)
    if provisioning_url:
        return require_provisioning_database_url(
            provisioning_url,
            source_name=DATABASE_PROVISIONING_URL_ENV,
        )

    runtime_url = env.get(DATABASE_RUNTIME_URL_ENV)
    if runtime_url:
        username = _safe_url_username(runtime_url)
        username_suffix = f" Username from {DATABASE_RUNTIME_URL_ENV}: {username}." if username else ""
        raise RuntimeError(
            f"{DATABASE_RUNTIME_URL_ENV} is runtime-only and cannot be used for test database provisioning. "
            f"Set {explicit_env} or {DATABASE_PROVISIONING_URL_ENV} for test bootstrap.{username_suffix}"
        )

    return default_url


def require_provisioning_database_url(database_url: str, *, source_name: str) -> str:
    """Reject runtime-looking logins before role/database provisioning starts."""
    username = make_url(database_url).username
    if username and "runtime" in username.lower():
        raise RuntimeError(
            f"{source_name} must be a provisioning-capable database URL, not a runtime-only login. "
            f"Username from {source_name}: {username}."
        )
    return database_url


def _safe_url_username(database_url: str) -> str | None:
    try:
        return make_url(database_url).username
    except Exception:
        return None

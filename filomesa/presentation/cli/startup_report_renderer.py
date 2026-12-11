"""Render the internal startup report for operators without raw exception data."""

from __future__ import annotations

from filomesa.infrastructure.server.startup_report import (
    StartupActionCondition,
    StartupDetailKey,
    StartupFailureReport,
    StartupMessageKey,
    StartupRemediationAction,
    StartupRemediationStep,
)

_SUMMARY_BY_MESSAGE: dict[StartupMessageKey, str] = {
    StartupMessageKey.BIND: "The server could not bind its listening address.",
    StartupMessageKey.CATALOG_RESTORE: "The persisted model catalog could not be restored.",
    StartupMessageKey.CLEANUP: "Startup cleanup reported a secondary failure.",
    StartupMessageKey.CONFIGURATION: "The backend configuration is not usable.",
    StartupMessageKey.COOKIE_SECURITY: "The configured cookie security policy is not allowed.",
    StartupMessageKey.DATABASE_CONNECTION: "The runtime database is not reachable.",
    StartupMessageKey.DATABASE_INSTALLATION: "The database installation has not completed setup.",
    StartupMessageKey.DATABASE_MIGRATION: "The runtime database migration revision is not current.",
    StartupMessageKey.DATABASE_PERMISSION: "The runtime database permissions are not ready.",
    StartupMessageKey.DATABASE_SCHEMA: "The runtime database schema is not compatible with this release.",
    StartupMessageKey.MAINTENANCE: "A maintenance service is degraded.",
    StartupMessageKey.PROVIDER_CONFIGURATION: "The provider configuration is not usable.",
    StartupMessageKey.PROVIDER_ACTIVE: "No active provider is available.",
    StartupMessageKey.RECOVERY: "Mandatory startup recovery could not be prepared.",
    StartupMessageKey.RUNTIME_WRITE_EPOCH: "The runtime write epoch is not ready.",
    StartupMessageKey.STORAGE: "The object storage backend is not reachable.",
    StartupMessageKey.UNEXPECTED_FAILURE: "An unexpected startup failure occurred.",
}

_ACTION_TEXT: dict[StartupRemediationAction, str] = {
    StartupRemediationAction.APPLY_DATABASE_UPGRADE: "`task db:upgrade -- apply --confirm-quiesced`",
    StartupRemediationAction.CHANGE_BIND_ADDRESS: "change the configured bind address or port",
    StartupRemediationAction.CHECK_CONFIGURATION: "check the backend configuration",
    StartupRemediationAction.CHECK_PROVIDER_CONFIGURATION: "check the provider configuration",
    StartupRemediationAction.CHECK_RECOVERY_CONFIGURATION: "check the recovery configuration",
    StartupRemediationAction.CHECK_STORAGE_CONFIGURATION: "check the storage configuration",
    StartupRemediationAction.FIX_COOKIE_SECURITY: "fix the cookie security settings",
    StartupRemediationAction.INSPECT_DIAGNOSTIC: "inspect the diagnostic log entry",
    StartupRemediationAction.PLAN_DATABASE_UPGRADE: "`task db:upgrade -- plan`",
    StartupRemediationAction.RECREATE_DISPOSABLE_DATABASE: "recreate the disposable local database",
    StartupRemediationAction.REPAIR_DATABASE_ARTIFACTS: "repair database artifacts with the provisioning owner",
    StartupRemediationAction.RETRY_STARTUP: "retry backend startup",
    StartupRemediationAction.RUN_BACKEND_DIAGNOSIS: "`filomesa server diagnose`",
    StartupRemediationAction.RUN_DATABASE_CHECKS: "`task db:check`",
    StartupRemediationAction.RUN_ORDERED_CUTOVER: "run the ordered runtime cutover",
    StartupRemediationAction.RUN_RUNTIME_WRITE_CHECK: "`task db:check:runtime-write`",
    StartupRemediationAction.STOP_APPLICATION_WRITERS: "stop application writers before applying changes",
    StartupRemediationAction.VERIFY_DATABASE_RELEASE: "verify the database release and artifact baseline",
    StartupRemediationAction.VERIFY_RUNTIME_DATABASE: "verify the runtime database URL and login",
}

_CONDITION_TEXT: dict[StartupActionCondition, str] = {
    StartupActionCondition.DISPOSABLE_DATABASE_ONLY: "disposable database only",
    StartupActionCondition.LOCAL_DEVELOPMENT_ONLY: "local development only",
    StartupActionCondition.PRODUCTION_ONLY: "production only",
    StartupActionCondition.PROVISIONING_AUTHORITY_REQUIRED: "provisioning authority required",
    StartupActionCondition.RETAINED_DATABASE_ONLY: "retained database only",
    StartupActionCondition.WRITERS_QUIESCED_REQUIRED: "writers must be quiesced",
}


def render_startup_report(report: StartupFailureReport) -> str:
    """Render a report using only closed message, detail, and action vocabularies."""
    message_key = StartupMessageKey(report.message_key)
    origin = str(report.origin)
    cookie_secure, cookie_same_site = _cookie_details(report)
    lines = ["Backend startup failed", f"Cause: {_cause_summary(message_key, cookie_secure, cookie_same_site)}"]
    if origin == "unexpected":
        lines.append(f"Diagnostic ID: {report.diagnostic_id}")
    if report.exception_type is not None:
        lines.append(f"Exception type: {report.exception_type}")
    if report.details:
        lines.append(
            "Details: "
            + "; ".join(f"{getattr(detail.key, 'value', detail.key)}={detail.value}" for detail in report.details)
        )
    if report.actions:
        lines.append("Next steps:")
        for index, step in enumerate(report.actions, start=1):
            lines.append(_render_step(index, step, cookie_secure, cookie_same_site))
    return "\n".join(lines)


def _cookie_details(report: StartupFailureReport) -> tuple[str | None, str | None]:
    details = {detail.key: detail.value for detail in report.details}
    return details.get(StartupDetailKey.COOKIE_SECURE), details.get(StartupDetailKey.COOKIE_SAME_SITE)


def _cause_summary(message_key: StartupMessageKey, cookie_secure: str | None, cookie_same_site: str | None) -> str:
    if message_key is not StartupMessageKey.COOKIE_SECURITY or cookie_secure is None or cookie_same_site is None:
        return _SUMMARY_BY_MESSAGE[message_key]
    if cookie_secure == "false" and cookie_same_site == "none":
        return "SameSite=None requires Secure=true, so this cookie combination is invalid."
    if cookie_secure == "false":
        return "cookie_secure=false is blocked by default by the server startup policy."
    return "cookie_same_site=none is blocked by default by the server startup policy."


def _render_step(
    index: int,
    step: StartupRemediationStep,
    cookie_secure: str | None,
    cookie_same_site: str | None,
) -> str:
    action_key = StartupRemediationAction(step.action)
    action = _ACTION_TEXT[action_key]
    if action_key is StartupRemediationAction.FIX_COOKIE_SECURITY and cookie_secure and cookie_same_site:
        action = _cookie_security_guidance(cookie_secure, cookie_same_site)
    if step.conditions:
        conditions = ", ".join(_CONDITION_TEXT[StartupActionCondition(item)] for item in step.conditions)
        action = f"{action} ({conditions})"
    return f"{index}. {action}"


def _cookie_security_guidance(cookie_secure: str, cookie_same_site: str) -> str:
    production = (
        "Production HTTPS: set FILOMESA_AUTH__COOKIE_SECURE=true together with "
        "FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, without --allow-insecure-cookies."
    )
    local = (
        "Local HTTP: set FILOMESA_AUTH__COOKIE_SECURE=false and "
        "FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, then run "
        "`uv run python -m filomesa server start --allow-insecure-cookies` (local development only)."
    )
    if cookie_secure == "false" and cookie_same_site == "none":
        invalid_pair = (
            " First change SameSite to lax or strict: --allow-insecure-cookies alone cannot repair "
            "SameSite=None/Secure=false, and Secure=true alone still leaves the SameSite CLI gate."
        )
    elif cookie_same_site == "none":
        invalid_pair = (
            " Secure=true with SameSite=None still requires explicit local-only opt-in; for local HTTP, "
            "use the Local HTTP settings below."
        )
    else:
        invalid_pair = ""
    return f"Fix the cookie security settings. {production} {local}{invalid_pair}"


__all__ = ["render_startup_report"]

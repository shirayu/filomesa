"""Tests for StartCommand._check_cookie_security."""

import argparse
import os
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr, ValidationError
from pytest import MonkeyPatch

from filomesa.domain.value_objects.system_config import CookieSameSite
from filomesa.infrastructure.config.environment_models import EnvironmentAuthSettings
from filomesa.presentation.cli.start_command import StartCommand
from tests.unit.presentation.cli.start_command_helpers import make_settings_with_auth

_MODULE = "filomesa.presentation.cli.start_command.rich_console"
_REQUIRED_ENVIRONMENT = {
    "FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER": "startup-test-refresh-pepper-0000000000",
    "FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER": "startup-test-session-pepper-000000",
    "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN": "startup-test-runtime-write-token-000000000000",
    "FILOMESA_STORAGE__BUCKET": "startup-test-media",
}


def _valid_auth(cookie_secure: bool, cookie_same_site: CookieSameSite) -> EnvironmentAuthSettings:
    return EnvironmentAuthSettings(
        cookie_secure=cookie_secure,
        cookie_same_site=cookie_same_site,
        refresh_token_hash_pepper=SecretStr("startup-test-refresh-pepper-0000000000"),
        auth_session_token_hash_pepper=SecretStr("startup-test-session-pepper-000000"),
    )


def test_secure_settings_pass() -> None:
    settings = make_settings_with_auth(cookie_secure=True, cookie_same_site=CookieSameSite.LAX)
    args = argparse.Namespace(allow_insecure_cookies=False)
    assert StartCommand()._check_cookie_security(args, settings) is True


def test_insecure_secure_flag_blocked_without_opt_in(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings_with_auth(cookie_secure=False, cookie_same_site=CookieSameSite.LAX)
    args = argparse.Namespace(allow_insecure_cookies=False)
    mock_console = MagicMock()
    monkeypatch.setattr(_MODULE, mock_console)

    result = StartCommand()._check_cookie_security(args, settings)

    assert result is False
    output = mock_console.print_error.call_args.args[0]
    assert "cookie_secure=false is blocked by default" in output
    assert "cookie_secure=false" in output
    assert "FILOMESA_AUTH__COOKIE_SECURE=false" in output


def test_same_site_none_blocked_without_opt_in(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings_with_auth(cookie_secure=True, cookie_same_site=CookieSameSite.NONE)
    args = argparse.Namespace(allow_insecure_cookies=False)
    mock_console = MagicMock()
    monkeypatch.setattr(_MODULE, mock_console)

    result = StartCommand()._check_cookie_security(args, settings)

    assert result is False
    output = mock_console.print_error.call_args.args[0]
    assert "cookie_same_site=none is blocked by default" in output
    assert "cookie_same_site=none" in output
    assert "FILOMESA_AUTH__COOKIE_SAME_SITE=none" not in output


def test_insecure_settings_allowed_with_flag() -> None:
    settings = make_settings_with_auth(cookie_secure=False, cookie_same_site=CookieSameSite.LAX)
    args = argparse.Namespace(allow_insecure_cookies=True)
    assert StartCommand()._check_cookie_security(args, settings) is True


def test_same_site_none_with_secure_allowed_by_explicit_local_opt_in() -> None:
    settings = make_settings_with_auth(cookie_secure=True, cookie_same_site=CookieSameSite.NONE)
    args = argparse.Namespace(allow_insecure_cookies=True)
    assert StartCommand()._check_cookie_security(args, settings) is True


def test_same_site_none_included_in_error_message(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings_with_auth(cookie_secure=True, cookie_same_site=CookieSameSite.NONE)
    args = argparse.Namespace(allow_insecure_cookies=False)
    mock_console = MagicMock()
    monkeypatch.setattr(_MODULE, mock_console)

    StartCommand()._check_cookie_security(args, settings)

    output = mock_console.print_error.call_args.args[0]
    assert "FILOMESA_AUTH__COOKIE_SAME_SITE=none" not in output


@pytest.mark.parametrize(
    ("secure", "same_site", "expected_cause", "expected_details", "expected_repair"),
    [
        (
            False,
            CookieSameSite.LAX,
            "cookie_secure=false is blocked by default by the server startup policy.",
            "Details: cookie_secure=false; cookie_same_site=lax",
            "Fix the cookie security settings. Production HTTPS: set FILOMESA_AUTH__COOKIE_SECURE=true "
            "together with FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, without --allow-insecure-cookies. "
            "Local HTTP: set FILOMESA_AUTH__COOKIE_SECURE=false and FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, "
            "then run `uv run python -m filomesa server start --allow-insecure-cookies` (local development only).",
        ),
        (
            True,
            CookieSameSite.NONE,
            "cookie_same_site=none is blocked by default by the server startup policy.",
            "Details: cookie_secure=true; cookie_same_site=none",
            "Fix the cookie security settings. Production HTTPS: set FILOMESA_AUTH__COOKIE_SECURE=true "
            "together with FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, without --allow-insecure-cookies. "
            "Local HTTP: set FILOMESA_AUTH__COOKIE_SECURE=false and FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, "
            "then run `uv run python -m filomesa server start --allow-insecure-cookies` (local development only). "
            "Secure=true with SameSite=None still requires explicit local-only opt-in; for local HTTP, "
            "use the Local HTTP settings below.",
        ),
    ],
)
def test_cookie_gate_reports_actual_cause_and_complete_repairs(
    monkeypatch: MonkeyPatch,
    secure: bool,
    same_site: CookieSameSite,
    expected_cause: str,
    expected_details: str,
    expected_repair: str,
) -> None:
    settings = make_settings_with_auth(cookie_secure=secure, cookie_same_site=same_site)
    mock_console = MagicMock()
    monkeypatch.setattr(_MODULE, mock_console)

    assert StartCommand()._check_cookie_security(argparse.Namespace(allow_insecure_cookies=False), settings) is False

    output = mock_console.print_error.call_args.args[0]
    expected = (
        "Backend startup failed\n"
        f"Cause: {expected_cause}\n"
        f"{expected_details}\n"
        f"Next steps:\n1. {expected_repair}\n"
        "2. retry backend startup (local development only)"
    )
    assert output == expected


def test_none_false_cookie_validation_has_stable_structured_identity() -> None:
    with pytest.raises(ValidationError) as caught:
        _valid_auth(False, CookieSameSite.NONE)

    errors = caught.value.errors(include_url=False)
    assert len(errors) == 1
    assert errors[0]["type"] == "cookie_same_site_none_requires_secure"


@pytest.mark.parametrize("allow_insecure_cookies", [False, True])
def test_handle_safely_reports_none_false_from_real_settings_loading(
    monkeypatch: MonkeyPatch,
    allow_insecure_cookies: bool,
) -> None:
    for name, value in _REQUIRED_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SAME_SITE", "none")
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_DOMAIN", "secret-cookie-domain.invalid")

    class FakeDatabaseManager:
        engine = object()

        def __init__(self, _: str) -> None:
            pass

        async def close(self) -> None:
            pass

    monkeypatch.setattr("filomesa.presentation.app_factory.DatabaseManager", FakeDatabaseManager)
    command = StartCommand()
    console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.start_command.rich_console", console)
    server_runner = MagicMock()
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", server_runner)
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://test:test@localhost/filomesa",
        host=None,
        port=None,
        reload=False,
        log_level=None,
        dev_frontend_ports="",
        dev_hosts="",
        allow_insecure_cookies=allow_insecure_cookies,
    )

    assert command.handle(args) is False

    output = console.print_error.call_args.args[0]
    assert "cookie_same_site=none" in output
    assert "cookie_secure=false" in output
    assert "--allow-insecure-cookies" in output
    assert "Secure=true alone" in output
    assert "startup-test-refresh-pepper-0000000000" not in output
    assert "startup-test-session-pepper-000000" not in output
    assert "secret-cookie-domain.invalid" not in output
    assert "SameSite=None requires cookie_secure=True" not in output
    server_runner.assert_not_called()


@pytest.mark.parametrize(
    ("overrides", "unsafe_value"),
    [
        (
            {
                "FILOMESA_AUTH__COOKIE_SECURE": "true",
                "FILOMESA_AUTH__COOKIE_SAME_SITE": "lax",
                "FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER": "startup-test-refresh-pepper-0000000000",
            },
            "startup-test-refresh-pepper-0000000000",
        ),
        (
            {
                "FILOMESA_AUTH__COOKIE_SECURE": "true",
                "FILOMESA_AUTH__COOKIE_SAME_SITE": "secret-cookie-input.invalid",
            },
            "secret-cookie-input.invalid",
        ),
        (
            {
                "FILOMESA_AUTH__COOKIE_SECURE": "true",
                "FILOMESA_AUTH__COOKIE_SAME_SITE": "lax",
                "FILOMESA_AUTH__COOKIE_DOMAIN": "secret-cookie-domain",
            },
            "secret-cookie-domain",
        ),
    ],
    ids=["unrelated-pepper", "invalid-cookie-field", "cookie-domain"],
)
def test_unrelated_settings_validation_keeps_configuration_report(
    monkeypatch: MonkeyPatch,
    overrides: dict[str, str],
    unsafe_value: str,
) -> None:
    for name, value in _REQUIRED_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)
    for name, value in overrides.items():
        monkeypatch.setenv(name, value)

    class FakeDatabaseManager:
        engine = object()

        def __init__(self, _: str) -> None:
            pass

        async def close(self) -> None:
            pass

    monkeypatch.setattr("filomesa.presentation.app_factory.DatabaseManager", FakeDatabaseManager)
    command = StartCommand()
    console = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.start_command.rich_console", console)
    server_runner = MagicMock()
    monkeypatch.setattr("filomesa.presentation.app_factory.create_app_with_routers", server_runner)
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://test:test@localhost/filomesa",
        host=None,
        port=None,
        reload=False,
        log_level=None,
        dev_frontend_ports="",
        dev_hosts="",
        allow_insecure_cookies=True,
    )

    assert command.handle(args) is False

    output = console.print_error.call_args.args[0]
    assert "The backend configuration is not usable." in output
    assert "configuration" in output.lower()
    assert "cookie security settings" not in output.lower()
    assert "SameSite=None requires cookie_secure=True" not in output
    assert "Input should" not in output
    assert "Value error" not in output
    assert unsafe_value not in output
    assert "startup-test-runtime-write-token-000000000000" not in output
    server_runner.assert_not_called()


@pytest.mark.parametrize(
    ("repair_secure", "same_site", "opt_in"),
    [
        (True, CookieSameSite.LAX, False),
        (True, CookieSameSite.STRICT, False),
        (False, CookieSameSite.LAX, True),
        (False, CookieSameSite.STRICT, True),
        (True, CookieSameSite.LAX, False),
        (True, CookieSameSite.STRICT, False),
        (False, CookieSameSite.LAX, True),
        (False, CookieSameSite.STRICT, True),
        (True, CookieSameSite.LAX, False),
        (True, CookieSameSite.STRICT, False),
        (False, CookieSameSite.LAX, True),
        (False, CookieSameSite.STRICT, True),
    ],
)
def test_complete_repairs_pass_real_model_validation_and_cookie_gate(
    repair_secure: bool,
    same_site: CookieSameSite,
    opt_in: bool,
) -> None:
    repaired_auth = _valid_auth(repair_secure, same_site)
    settings = make_settings_with_auth(
        cookie_secure=repaired_auth.cookie_secure,
        cookie_same_site=repaired_auth.cookie_same_site,
    )

    assert StartCommand()._check_cookie_security(argparse.Namespace(allow_insecure_cookies=opt_in), settings) is True


def test_false_none_failure_report_has_literal_complete_guidance(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings_with_auth()
    settings = settings.model_copy(
        update={
            "auth": settings.auth.model_copy(update={"cookie_secure": False, "cookie_same_site": CookieSameSite.NONE})
        }
    )
    mock_console = MagicMock()
    monkeypatch.setattr(_MODULE, mock_console)

    assert StartCommand()._check_cookie_security(argparse.Namespace(allow_insecure_cookies=False), settings) is False

    assert mock_console.print_error.call_args.args[0] == (
        "Backend startup failed\n"
        "Cause: SameSite=None requires Secure=true, so this cookie combination is invalid.\n"
        "Details: cookie_secure=false; cookie_same_site=none\n"
        "Next steps:\n"
        "1. Fix the cookie security settings. Production HTTPS: set FILOMESA_AUTH__COOKIE_SECURE=true "
        "together with FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, without --allow-insecure-cookies. "
        "Local HTTP: set FILOMESA_AUTH__COOKIE_SECURE=false and FILOMESA_AUTH__COOKIE_SAME_SITE=lax or strict, "
        "then run `uv run python -m filomesa server start --allow-insecure-cookies` (local development only). "
        "First change SameSite to lax or strict: --allow-insecure-cookies alone cannot repair "
        "SameSite=None/Secure=false, and Secure=true alone still leaves the SameSite CLI gate.\n"
        "2. retry backend startup (local development only)"
    )


def test_handle_returns_false_when_cookie_security_fails(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings_with_auth(cookie_secure=False)
    cmd = StartCommand()
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://filomesa:password@localhost:5432/filomesa",
        host=None,
        port=None,
        reload=False,
        log_level=None,
        dev_frontend_ports="",
        dev_hosts="",
        allow_insecure_cookies=False,
    )
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    mock_console = MagicMock()
    monkeypatch.setattr(_MODULE, mock_console)

    assert cmd.handle(args) is False
    mock_console.print_error.assert_called_once()


def test_reload_mode_does_not_propagate_allow_insecure_flag(monkeypatch: MonkeyPatch) -> None:
    settings = make_settings_with_auth(cookie_secure=False)
    cmd = StartCommand()
    args = argparse.Namespace(
        database_url="postgresql+asyncpg://filomesa:password@localhost:5432/filomesa",
        host=None,
        port=None,
        reload=True,
        log_level=None,
        dev_frontend_ports="",
        dev_hosts="",
        allow_insecure_cookies=True,
    )
    monkeypatch.delenv("FILOMESA_ALLOW_INSECURE_COOKIES", raising=False)
    monkeypatch.setattr(cmd, "_load_settings", MagicMock(return_value=settings))
    monkeypatch.setattr(cmd, "_check_runtime_write_epoch_readiness", MagicMock(return_value=True))
    monkeypatch.setattr("uvicorn.run", MagicMock())
    monkeypatch.setattr(_MODULE, MagicMock())

    cmd.handle(args)

    assert os.getenv("FILOMESA_ALLOW_INSECURE_COOKIES") is None

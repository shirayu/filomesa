import argparse

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.value_objects.system_config import CookieSameSite
from filomesa.infrastructure.config.environment_models import is_cookie_security_validation_error
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.console import rich_console
from filomesa.infrastructure.logging import get_logger, resolve_log_level_override, setup_logging
from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup
from filomesa.infrastructure.server.reload_supervisor import run_reload_server
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailureKind,
    StartupFailureReport,
    StartupMessageKey,
    build_expected_startup_report,
    default_startup_actions,
    report_from_exception,
    safe_startup_traceback,
    startup_report_log_fields,
)
from filomesa.presentation.cli.base import BaseCommand
from filomesa.presentation.cli.start_runtime import (
    exit_ok_from_supervisor,
    handle_uvicorn_error,
    suppress_uvicorn_signal_reraise,
)
from filomesa.presentation.cli.startup_failure_output import (
    print_startup_report,
    print_terminal_startup_report,
    safe_startup_detail,
)
from filomesa.presentation.constants import EnvVar

logger = get_logger(__name__)


class StartCommand(BaseCommand):
    """Start the server."""

    name = "start"
    help = "Start the filomesa server"
    requires_database = True

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add server start arguments."""
        parser.add_argument("--reload", action="store_true", help="Enable auto-reload for development")
        parser.add_argument(
            "--dev-frontend-ports",
            type=str,
            default="",
            help="Comma-separated list of frontend development ports for CORS",
        )
        parser.add_argument(
            "--dev-hosts",
            type=str,
            default="",
            help="Comma-separated list of development hosts for CORS",
        )
        parser.add_argument(
            "--allow-insecure-cookies",
            action="store_true",
            help=(
                "Allow insecure cookie settings (cookie_secure=false or cookie_same_site=none). "
                "For local HTTP development only — never use in production."
            ),
        )
        parser.add_argument(
            "--browser-check-fake-upstream-url",
            type=str,
            default="",
            help="Browser-check-only fake upstream base URL (must end in /v1).",
        )
        parser.add_argument(
            "--browser-check-provider-id",
            type=str,
            default="",
            help="Browser-check-only in-memory provider ID.",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle server start."""
        try:
            settings = self._load_settings(args)
        except Exception as error:
            if is_cookie_security_validation_error(error):
                report = _cookie_security_report(cookie_secure=False, cookie_same_site=CookieSameSite.NONE)
            else:
                report = report_from_exception(
                    error,
                    kind=StartupFailureKind.CONFIGURATION,
                    check_id=StartupCheckId.CONFIGURATION,
                    details=(safe_startup_detail(StartupDetailKey.ENVIRONMENT_CLASS, "runtime"),),
                )
            setup_logging(force=True)
            logger.error(
                "Backend startup failed",
                extra={
                    "startup_report": startup_report_log_fields(report),
                    "startup_traceback": safe_startup_traceback(error),
                },
            )
            print_startup_report(rich_console, report, title="Configuration Error")
            return False

        if not self._check_cookie_security(args, settings):
            return False

        if not self._check_runtime_write_epoch_readiness(settings):
            return False

        fake_startup = self._resolve_browser_check_fake_startup(args)
        if fake_startup is False:
            return False
        if fake_startup is True:
            return False

        host = settings.api.host
        port = settings.api.port
        log_level = settings.logging.level.lower()
        reload_enabled = args.reload if hasattr(args, "reload") else False
        setup_logging(
            log_level=resolve_log_level_override(settings.logging.level),
            log_format=settings.logging.format,
            force=True,
        )

        rich_console.print_header("🚀 Starting FiloMesa Server", f"Listening on http://{host}:{port}")
        if reload_enabled:
            rich_console.print_info("Auto-reload enabled for development")

        try:
            if reload_enabled:
                return self._run_reload_mode(args, host, port, log_level)

            return self._run_standard_mode(
                args, settings, host, port, log_level, reload_enabled, fake_startup=fake_startup
            )
        except KeyboardInterrupt:
            # uvicorn.run() normally intercepts SIGINT/SIGTERM itself and returns normally
            # after the lifespan shutdown branch completes (handled by
            # _exit_ok_from_supervisor above). A KeyboardInterrupt reaching here means a
            # forced second signal broke out of uvicorn's own graceful-shutdown wait before
            # the supervisor reached a terminal state, so the closed process result is not
            # trustworthy here and this is not reported as a clean stop.
            rich_console.print_info("\nServer stopped by user (forced)")
            return False
        except Exception as error:
            report = report_from_exception(
                error,
                kind=StartupFailureKind.LIFECYCLE,
                check_id=StartupCheckId.LIFECYCLE,
                details=(safe_startup_detail(StartupDetailKey.SERVICE, "startup_lifecycle"),),
            )
            logger.error(
                "Backend startup failed",
                extra={
                    "startup_report": startup_report_log_fields(report),
                    "startup_traceback": safe_startup_traceback(error),
                },
            )
            print_startup_report(rich_console, report, title="Server Startup Error")
            return False

    def _load_settings(self, args: argparse.Namespace) -> Settings:
        import asyncio

        from filomesa.presentation.app_factory import load_runtime_settings

        return asyncio.run(load_runtime_settings(args.database_url))

    def _check_cookie_security(self, args: argparse.Namespace, settings: Settings) -> bool:
        """Reject insecure cookie settings unless --allow-insecure-cookies is given."""
        if settings.auth.cookie_secure and settings.auth.cookie_same_site is not CookieSameSite.NONE:
            return True

        allow = getattr(args, "allow_insecure_cookies", False)
        if allow:
            return True

        report = _cookie_security_report(
            cookie_secure=settings.auth.cookie_secure,
            cookie_same_site=settings.auth.cookie_same_site,
        )
        print_startup_report(rich_console, report, title="Security Configuration Error")
        return False

    def _check_runtime_write_epoch_readiness(self, settings: Settings) -> bool:
        """Run the runtime write epoch gate before uvicorn can emit a lifespan traceback."""
        from filomesa.presentation.cli.runtime_write_preflight import (
            check_runtime_write_epoch_readiness,
        )

        report = check_runtime_write_epoch_readiness(settings)
        if report is not None:
            print_startup_report(rich_console, report, title="Runtime Write Epoch Not Ready")
            return False
        return True

    def _resolve_browser_check_fake_startup(self, args: argparse.Namespace) -> BrowserCheckFakeStartup | None | bool:
        """Validate and build the dev-only fake startup handoff, if requested."""
        from filomesa.presentation.cli.browser_check_arguments import resolve_fake_startup

        return resolve_fake_startup(args, console=rich_console)

    def _run_reload_mode(
        self,
        args: argparse.Namespace,
        host: str,
        port: int,
        log_level: str,
    ) -> bool:
        import os

        if args.dev_frontend_ports:
            os.environ[EnvVar.DEV_FRONTEND_PORTS] = args.dev_frontend_ports
        if args.dev_hosts:
            os.environ[EnvVar.DEV_HOSTS] = args.dev_hosts

        try:
            return run_reload_server(
                app_import="filomesa.presentation.server_factory:create_app_factory",
                host=host,
                port=port,
                log_level=log_level,
            )
        except OSError as e:
            return self._handle_uvicorn_error(host, port, e)

    def _run_standard_mode(
        self,
        args: argparse.Namespace,
        settings: Settings,
        host: str,
        port: int,
        log_level: str,
        reload_enabled: bool,
        *,
        fake_startup: BrowserCheckFakeStartup | None = None,
    ) -> bool:
        import uvicorn

        from filomesa.presentation.app_factory import create_app_with_routers, parse_cors_from_strings

        cors_settings = parse_cors_from_strings(args.dev_frontend_ports, args.dev_hosts)
        app = create_app_with_routers(
            settings=settings,
            cors_settings=cors_settings,
            browser_check_fake_startup=fake_startup,
        )

        try:
            with suppress_uvicorn_signal_reraise():
                uvicorn.run(
                    app,
                    host=host,
                    port=port,
                    reload=reload_enabled,
                    log_level=log_level,
                    log_config=None,
                    access_log=True,
                )
        except OSError as e:
            return self._handle_uvicorn_error(host, port, e)

        result = exit_ok_from_supervisor(app)
        if not result:
            print_terminal_startup_report(rich_console, app)
        return result

    def _handle_uvicorn_error(self, host: str, port: int, error: OSError) -> bool:
        return handle_uvicorn_error(host, port, error, console=rich_console)


def _cookie_security_report(*, cookie_secure: bool, cookie_same_site: CookieSameSite) -> StartupFailureReport:
    return build_expected_startup_report(
        kind=StartupFailureKind.COOKIE_SECURITY,
        error_code=ServerErrorCode.CONFIGURATION_ERROR,
        message_key=StartupMessageKey.COOKIE_SECURITY,
        check_id=StartupCheckId.COOKIE_SECURITY,
        details=(
            safe_startup_detail(StartupDetailKey.COOKIE_SECURE, str(cookie_secure).lower()),
            safe_startup_detail(StartupDetailKey.COOKIE_SAME_SITE, cookie_same_site.value),
        ),
        actions=default_startup_actions(StartupFailureKind.COOKIE_SECURITY),
    )

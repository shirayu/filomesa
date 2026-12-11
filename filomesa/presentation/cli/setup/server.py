"""Start the minimal setup-only server."""

import argparse
from pathlib import Path

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand
from filomesa.presentation.setup_server.static import get_default_setup_static_dir


class SetupServerCommand(BaseCommand):
    """Serve setup status/completion only; no provisioning credential is accepted."""

    name = "server"
    help = "Start the minimal setup-only HTTP server"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument(
            "database_url",
            nargs="?",
            help="Runtime-only database URL (never a provisioning/operator URL)",
        )
        parser.add_argument(
            "--database-url-file",
            type=Path,
            help="Owner-only file containing the runtime-only database URL",
        )
        parser.add_argument("--host", default="127.0.0.1", help="Bind host")
        parser.add_argument("--port", type=int, default=41000, help="Bind port")
        parser.add_argument(
            "--static-dir",
            type=Path,
            default=get_default_setup_static_dir(),
            help="Optional built setup frontend directory to serve",
        )

    def handle(self, args: argparse.Namespace) -> bool:
        import uvicorn

        from filomesa.presentation.setup_server.app_factory import create_setup_app

        raw_database_url: object = getattr(args, "database_url", None)
        database_url_argument = raw_database_url if isinstance(raw_database_url, str) else None
        raw_database_url_file: object = getattr(args, "database_url_file", None)
        database_url_file = raw_database_url_file if isinstance(raw_database_url_file, Path) else None
        if database_url_argument is not None and database_url_file is not None:
            rich_console.print_error(
                "Provide the runtime database URL either as an argument or through --database-url-file, not both.",
                title="Configuration Error",
            )
            return False
        if database_url_argument is None and database_url_file is None:
            rich_console.print_error("A runtime database URL is required.", title="Configuration Error")
            return False
        if database_url_argument is not None:
            database_url = database_url_argument
        else:
            assert database_url_file is not None
            try:
                database_url = read_owner_only_value(database_url_file, label="Runtime database URL file")
            except AppException as exc:
                rich_console.print_error(
                    exc.message or "Could not read the runtime database URL file.",
                    title="Configuration Error",
                )
                return False
        app = create_setup_app(database_url=database_url, static_dir=args.static_dir)
        config = uvicorn.Config(app, host=args.host, port=args.port, log_level="info")
        server = uvicorn.Server(config)
        app.state.uvicorn_server = server

        rich_console.print_header("Starting setup server", f"Listening on http://{args.host}:{args.port}")
        try:
            server.run()
        except KeyboardInterrupt:
            rich_console.print_info("\nSetup server stopped by user")
            return True
        return True


__all__ = ["SetupServerCommand"]

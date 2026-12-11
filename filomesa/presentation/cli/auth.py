from __future__ import annotations

import argparse
import ipaddress
import os
import warnings
from getpass import GetPassWarning, getpass
from typing import Any
from urllib.parse import urlsplit

from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.auth_api_key import ApiKeyCommands
from filomesa.presentation.cli.auth_state import CLIAuthKind, CLIAuthState
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import (
    create_api_client,
    create_auth_store,
    print_cli_error,
    require_authenticated_auth_state,
    require_server_auth_state,
    save_auth_state,
    validate_auth_state_payload,
)
from filomesa.presentation.constants import APIPrefix, APIRoute, EnvVar


class LoginCommand(BaseCommand):
    """Persist authenticated CLI connection information."""

    name = "login"
    help = "Authenticate against a server and save the active profile"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add login arguments."""
        parser.add_argument("--server", type=str, help="Server base URL")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle login command."""
        try:
            saved_state, authenticated_user = self._authenticate(args)
            save_auth_state(saved_state)
        except AppException as exc:
            print_cli_error(exc, title="Login Failed")
            return False
        if saved_state.credential_type is None:
            raise AppException(
                AuthErrorCode.TOKEN_MISSING,
                message="Authenticated CLI auth state is missing credential_type.",
            )

        rich_console.print_success("Saved authenticated CLI auth state.", title="Login Successful")
        rich_console.print_table_row("server", str(saved_state.server_url))
        rich_console.print_table_row("auth_type", saved_state.credential_type.value)
        rich_console.print_table_row("username", authenticated_user.username)
        return True

    def _authenticate(self, args: argparse.Namespace) -> tuple[CLIAuthState, Any]:
        """Authenticate with a hidden or environment-supplied API key."""
        server = args.server
        if server is None:
            server = str(require_server_auth_state().server_url)
        return self._authenticate_with_api_key(server, _read_api_key())

    def _authenticate_with_api_key(self, server: str, api_key: str) -> tuple[CLIAuthState, Any]:
        """Validate an API key with `/api/users/me` and persist it for future CLI calls."""
        state = validate_auth_state_payload(
            {
                "server_url": server,
                "credential_type": CLIAuthKind.API_KEY,
                "api_key": api_key,
            }
        )
        if _is_insecure_remote_http(str(state.server_url)):
            rich_console.print_warning(
                "The API key will be sent over unencrypted HTTP to a non-loopback server.",
                title="Insecure Server URL",
            )
        client = create_api_client(state)
        from filomesa.presentation.schemas.responses.auth import UserResponse

        response = client.request_model(
            "GET",
            f"{APIPrefix.API}/users{APIRoute.USER_ME}",
            response_model=UserResponse,
        )
        return state, response


def _read_api_key() -> str:
    """Read the CLI API key from its environment variable or hidden terminal input."""
    api_key = os.environ.get(EnvVar.CLI_API_KEY)
    if api_key:
        return api_key
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            api_key = getpass("API key: ")
    except GetPassWarning as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "Hidden API key input is unavailable. Use a terminal that supports echo-free input.",
        ) from exc
    except (EOFError, KeyboardInterrupt) as exc:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "API key input cancelled.") from exc
    if not api_key:
        raise AppException(ValidationErrorCode.FIELD_REQUIRED, "An API key is required.")
    return api_key


def _is_insecure_remote_http(server_url: str) -> bool:
    """Identify cleartext HTTP destinations outside loopback."""
    parsed = urlsplit(server_url)
    if parsed.scheme.lower() != "http" or parsed.hostname is None:
        return False
    hostname = parsed.hostname.lower().rstrip(".")
    if hostname == "localhost":
        return False
    try:
        return not ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        return True


class WhoAmICommand(BaseCommand):
    """Show the current authenticated user."""

    name = "whoami"
    help = "Show the current authenticated user"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add whoami arguments."""
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle whoami command."""
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            from filomesa.presentation.schemas.responses.auth import UserResponse

            response = client.request_model(
                "GET",
                f"{APIPrefix.API}/users{APIRoute.USER_ME}",
                response_model=UserResponse,
            )
        except AppException as exc:
            print_cli_error(exc, title="WhoAmI Failed")
            return False

        rich_console.print_header("Authenticated User", subtitle=str(auth_state.server_url))
        rich_console.print_table_row("id", str(response.id))
        rich_console.print_table_row("username", response.username)
        rich_console.print_table_row("email", str(response.email))
        rich_console.print_table_row("role", str(response.role))
        rich_console.print_table_row("active", str(response.is_active))
        return True


class LogoutCommand(BaseCommand):
    """Clear the active CLI profile."""

    name = "logout"
    help = "Remove the active saved authentication profile"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add logout arguments."""
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle logout command."""
        try:
            store = create_auth_store()
            auth_state = store.load()
        except AppException as exc:
            print_cli_error(exc, title="Logout Failed")
            return False

        if auth_state is None:
            rich_console.print_info("No saved CLI auth state found.")
            return True

        if auth_state.server_url is None:
            store.clear()
        else:
            store.save(auth_state.model_copy(update={"credential_type": None, "api_key": None}))

        rich_console.print_success("Cleared saved authentication token.")
        if auth_state.server_url is not None:
            rich_console.print_table_row("server", str(auth_state.server_url))
        return True


class AuthCommands(BaseCommandGroup):
    """Authentication CLI commands."""

    name = "auth"
    help = "Authentication commands"
    commands = {
        "login": LoginCommand,
        "whoami": WhoAmICommand,
        "logout": LogoutCommand,
        "api-key": ApiKeyCommands,
    }

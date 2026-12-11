import argparse

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import create_api_client, print_cli_error, require_authenticated_auth_state
from filomesa.presentation.constants import APIPrefix, APIRoute


class ListApiKeyCommand(BaseCommand):
    """List API keys for the current user."""

    name = "list"
    help = "List API keys"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add API key list arguments."""
        parser.add_argument("--offset", type=int, default=0, help="Number of API keys to skip")
        parser.add_argument("--limit", type=int, default=100, help="Maximum number of API keys to return")
        parser.add_argument("--all", action="store_true", help="List all API keys (admin only)")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle API key list command."""
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            from filomesa.presentation.schemas.responses.api_key import ApiKeyListResponse

            path = (
                f"{APIPrefix.API}{APIRoute.AUTH_API_KEYS_ALL}?offset={args.offset}&limit={args.limit}"
                if args.all
                else f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEYS}?offset={args.offset}&limit={args.limit}"
            )
            response = client.request_model("GET", path, response_model=ApiKeyListResponse)
        except AppException as exc:
            print_cli_error(exc, title="API Key List Failed")
            return False

        rich_console.print_header("API Keys")
        for api_key in response.api_keys:
            rich_console.print_table_row(str(api_key.id), f"{api_key.name} ({api_key.scope.value})")
        return True


class DeactivateApiKeyCommand(BaseCommand):
    """Deactivate an API key."""

    name = "deactivate"
    help = "Deactivate an API key"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add API key deactivate arguments."""
        parser.add_argument("--api-key-id", required=True, type=str, help="API key ID to deactivate")

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle API key deactivate command."""
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            from filomesa.presentation.schemas.responses.api_key import ApiKeyDeactivateResponse

            response = client.request_model(
                "DELETE",
                f"{APIPrefix.AUTH}{APIRoute.AUTH_API_KEY_BY_ID.format(api_key_id=args.api_key_id)}",
                response_model=ApiKeyDeactivateResponse,
            )
        except AppException as exc:
            print_cli_error(exc, title="API Key Deactivate Failed")
            return False

        rich_console.print_success(response.message)
        rich_console.print_table_row("api_key_id", str(response.deactivated_key_id))
        return True


class ApiKeyCommands(BaseCommandGroup):
    """API key management CLI commands."""

    name = "api-key"
    help = "API key management commands"
    commands = {
        "list": ListApiKeyCommand,
        "deactivate": DeactivateApiKeyCommand,
    }

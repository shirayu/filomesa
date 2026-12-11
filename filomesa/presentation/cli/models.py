import argparse

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import create_api_client, print_cli_error, require_authenticated_auth_state
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.schemas.responses.model_catalog import ListModelsResponse


class ListModelsCommand(BaseCommand):
    """List models available from the configured server."""

    name = "list"
    help = "List models available from the configured server"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        """Add models list arguments."""
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        """Handle models list command."""
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            response = client.request_model(
                "GET",
                f"{APIPrefix.API}{APIRoute.CHAT_MODELS}",
                response_model=ListModelsResponse,
            )
        except AppException as exc:
            print_cli_error(exc, title="Models List Failed")
            return False

        rich_console.print_header("Available Models", subtitle=str(auth_state.server_url))
        if not response.models:
            rich_console.print_info("No models available.")
            return True

        for model in response.models:
            provider = model.provider or "-"
            label = model.id
            if model.name and model.name != model.id:
                label = f"{model.id} ({model.name})"
            rich_console.print_table_row(label, provider)

        if response.partial_errors:
            for partial_error in response.partial_errors:
                rich_console.print_warning(partial_error)

        return True


class ModelCommands(BaseCommandGroup):
    """Model discovery CLI commands."""

    name = "models"
    help = "Model discovery commands"
    commands = {
        "list": ListModelsCommand,
    }

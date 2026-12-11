import argparse

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import create_settings_store, print_cli_error, require_authenticated_auth_state
from filomesa.presentation.cli.config_settings import (
    fetch_available_models,
    resolve_alias_value,
    set_alias_value,
    unset_alias_value,
)
from filomesa.presentation.cli.settings import CLISettings


class SetAliasCommand(BaseCommand):
    """Set a model alias."""

    name = "set"
    help = "Set a CLI-local model alias"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("alias", type=str, help="Alias name")
        parser.add_argument("model", type=str, help="Model identifier")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            auth_state = require_authenticated_auth_state()
            available_models = fetch_available_models(auth_state)
            settings_store = create_settings_store()
            settings = settings_store.load() or CLISettings()
            updated_settings = set_alias_value(args.alias, args.model, settings, available_models)
            settings_store.save(updated_settings)
        except AppException as exc:
            print_cli_error(exc, title="Config Alias Set Failed")
            return False

        rich_console.print_success("Updated CLI-local model alias.")
        rich_console.print_table_row(args.alias, updated_settings.model_aliases[args.alias])
        return True


class GetAliasCommand(BaseCommand):
    """Get a model alias."""

    name = "get"
    help = "Get a CLI-local model alias"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("alias", type=str, help="Alias name")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            settings = create_settings_store().load() or CLISettings()
            rich_console.print_plain(resolve_alias_value(args.alias, settings))
        except AppException as exc:
            print_cli_error(exc, title="Config Alias Get Failed")
            return False
        return True


class ListAliasCommand(BaseCommand):
    """List model aliases."""

    name = "list"
    help = "List CLI-local model aliases"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        del args
        try:
            settings = create_settings_store().load() or CLISettings()
        except AppException as exc:
            print_cli_error(exc, title="Config Alias List Failed")
            return False

        rich_console.print_header("Model Aliases")
        if not settings.model_aliases:
            rich_console.print_info("No CLI-local model aliases found.")
            return True

        for alias, model in sorted(settings.model_aliases.items()):
            rich_console.print_table_row(alias, model)
        return True


class UnsetAliasCommand(BaseCommand):
    """Unset a model alias."""

    name = "unset"
    help = "Unset a CLI-local model alias"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("alias", type=str, help="Alias name")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            settings_store = create_settings_store()
            settings = settings_store.load() or CLISettings()
            updated_settings = unset_alias_value(args.alias, settings)
            settings_store.save(updated_settings)
        except AppException as exc:
            print_cli_error(exc, title="Config Alias Unset Failed")
            return False

        rich_console.print_success("Unset CLI-local model alias.")
        rich_console.print_table_row(args.alias, "(removed)")
        return True


class AliasCommands(BaseCommandGroup):
    """CLI model alias commands."""

    name = "alias"
    help = "CLI-local model alias commands"
    commands = {
        "set": SetAliasCommand,
        "get": GetAliasCommand,
        "list": ListAliasCommand,
        "unset": UnsetAliasCommand,
    }

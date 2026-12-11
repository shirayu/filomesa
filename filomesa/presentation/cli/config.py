import argparse

from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import (
    create_auth_store,
    create_settings_store,
    print_cli_error,
    require_authenticated_auth_state,
)
from filomesa.presentation.cli.config_alias import (
    AliasCommands,
    GetAliasCommand,
    ListAliasCommand,
    SetAliasCommand,
    UnsetAliasCommand,
)
from filomesa.presentation.cli.config_settings import (
    fetch_available_models,
    normalize_cli_config_key,
    resolve_cli_local_value,
    unset_cli_local_value,
    update_cli_local_value,
)
from filomesa.presentation.cli.settings import CLIConfigKey, CLISettings

CLI_CONFIG_KEY_CHOICES = tuple(CLIConfigKey)


class ShowConfigCommand(BaseCommand):
    """Show saved CLI-local configuration."""

    name = "show"
    help = "Show saved CLI-local settings and auth state"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        del args
        try:
            auth_store = create_auth_store()
            settings_store = create_settings_store()
            auth_state = auth_store.load()
            settings = settings_store.load() or CLISettings()
        except AppException as exc:
            print_cli_error(exc, title="Config Show Failed")
            return False

        rich_console.print_header("CLI Config", subtitle=str(settings_store.settings_path))
        rich_console.print_table_row("settings_path", str(settings_store.settings_path))
        rich_console.print_table_row("auth_path", str(auth_store.auth_path))
        rich_console.print_table_row("server_url", resolve_cli_local_value("server_url", auth_state, settings))
        rich_console.print_table_row("output_format", settings.output_format.value)
        rich_console.print_table_row("default_temp_mode", str(settings.default_temp_mode).lower())
        rich_console.print_table_row("default_session_behavior", settings.default_session_behavior.value)
        rich_console.print_table_row("default_model", settings.default_model or "(not set)")
        rich_console.print_table_row(
            "resolved_default_model", settings.resolve_model_reference(settings.default_model) or "(not set)"
        )
        rich_console.print_table_row("model_alias_count", str(len(settings.model_aliases)))
        rich_console.print_table_row(
            "auth_type",
            auth_state.credential_type.value if auth_state and auth_state.credential_type is not None else "(none)",
        )
        rich_console.print_table_row("credential_saved", "yes" if auth_state and auth_state.auth_value else "no")
        rich_console.print_info("Remote runtime settings are managed via `filomesa server-config ...`.")
        return True


class GetConfigCommand(BaseCommand):
    """Read a single CLI-local config value."""

    name = "get"
    help = "Get a saved CLI-local config value"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("key", type=CLIConfigKey, choices=CLI_CONFIG_KEY_CHOICES, help="Config key")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            auth_state = create_auth_store().load()
            settings = create_settings_store().load() or CLISettings()
            rich_console.print_plain(resolve_cli_local_value(args.key, auth_state, settings))
        except AppException as exc:
            print_cli_error(exc, title="Config Get Failed")
            return False
        return True


class SetConfigCommand(BaseCommand):
    """Update a single CLI-local config value."""

    name = "set"
    help = "Set a saved CLI-local config value"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("key", type=CLIConfigKey, choices=CLI_CONFIG_KEY_CHOICES, help="Config key")
        parser.add_argument("value", type=str, help="Config value")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            auth_store = create_auth_store()
            settings_store = create_settings_store()
            auth_state = auth_store.load()
            settings = settings_store.load() or CLISettings()
            available_models: set[str] | None = None
            if normalize_cli_config_key(args.key) is CLIConfigKey.DEFAULT_MODEL:
                available_models = fetch_available_models(require_authenticated_auth_state())
            updated_auth_state, updated_settings = update_cli_local_value(
                args.key, args.value, auth_state, settings, available_models
            )
            if updated_auth_state is not None:
                auth_store.save(updated_auth_state)
            settings_store.save(updated_settings)
        except AppException as exc:
            print_cli_error(exc, title="Config Update Failed")
            return False

        rich_console.print_success("Updated CLI-local setting.")
        rich_console.print_table_row(args.key, resolve_cli_local_value(args.key, updated_auth_state, updated_settings))
        if args.key == "server_url" and auth_state is not None and auth_state.auth_value is not None:
            rich_console.print_warning(
                "Saved credential was kept. Its validity is not verified until `auth whoami` succeeds."
            )
        return True


class UnsetConfigCommand(BaseCommand):
    """Reset one CLI-local config value to its default."""

    name = "unset"
    help = "Unset a saved CLI-local config value"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("key", type=CLIConfigKey, choices=CLI_CONFIG_KEY_CHOICES, help="Config key")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            auth_store = create_auth_store()
            settings_store = create_settings_store()
            auth_state = auth_store.load()
            settings = settings_store.load() or CLISettings()
            updated_auth_state, updated_settings = unset_cli_local_value(args.key, auth_state, settings)
            if updated_auth_state is None:
                auth_store.clear()
            else:
                auth_store.save(updated_auth_state)
            settings_store.save(updated_settings)
        except AppException as exc:
            print_cli_error(exc, title="Config Unset Failed")
            return False

        rich_console.print_success("Unset CLI-local setting.")
        rich_console.print_table_row(args.key, resolve_cli_local_value(args.key, updated_auth_state, updated_settings))
        return True


class SetServerCommand(BaseCommand):
    """Update the saved CLI server URL."""

    name = "set-server"
    help = "Set the saved CLI server URL"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--server", required=True, type=str, help="Server base URL")

    def handle(self, args: argparse.Namespace) -> bool:
        return SetConfigCommand().handle(argparse.Namespace(key="server_url", value=args.server))


class ClearAuthCommand(BaseCommand):
    """Clear saved CLI auth credentials while preserving the server URL."""

    name = "clear-auth"
    help = "Clear saved CLI auth credentials"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        del args
        try:
            auth_store = create_auth_store()
            auth_state = auth_store.load()
        except AppException as exc:
            print_cli_error(exc, title="Config Clear Auth Failed")
            return False

        if auth_state is None:
            rich_console.print_info("No saved CLI auth state found.")
            return True

        if auth_state.server_url is None:
            auth_store.clear()
        else:
            auth_store.save(auth_state.model_copy(update={"credential_type": None, "api_key": None}))

        rich_console.print_success("Cleared saved CLI auth credential.")
        if auth_state.server_url is not None:
            rich_console.print_table_row("server_url", str(auth_state.server_url))
        return True


class ConfigCommands(BaseCommandGroup):
    """CLI configuration commands."""

    name = "config"
    help = "CLI-local configuration commands"
    commands = {
        "show": ShowConfigCommand,
        "get": GetConfigCommand,
        "set": SetConfigCommand,
        "unset": UnsetConfigCommand,
        "alias": AliasCommands,
        "set-server": SetServerCommand,
        "clear-auth": ClearAuthCommand,
    }


__all__ = [
    "AliasCommands",
    "ClearAuthCommand",
    "ConfigCommands",
    "GetAliasCommand",
    "GetConfigCommand",
    "ListAliasCommand",
    "SetAliasCommand",
    "SetConfigCommand",
    "SetServerCommand",
    "ShowConfigCommand",
    "UnsetAliasCommand",
    "UnsetConfigCommand",
]

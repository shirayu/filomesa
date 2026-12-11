import argparse
import json
from pathlib import Path
from typing import Any, TypeGuard

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.api_client_types import CLIAPIClientInterface
from filomesa.presentation.cli.base import BaseCommand, BaseCommandGroup
from filomesa.presentation.cli.common import (
    create_api_client,
    print_cli_error,
    require_authenticated_auth_state,
)
from filomesa.presentation.constants import APIPrefix, APIRoute


def _response_to_update_request(response: Any) -> Any:
    from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest

    payload = {
        "cors": {
            "origins": response.cors.origins,
            "credentials": response.cors.credentials,
            "methods": response.cors.methods,
            "headers": response.cors.headers,
        },
        "security_headers": response.security.model_dump(),
        "llm_provider": {
            "provider_type": response.llm_provider.provider_type,
            "base_url": response.llm_provider.base_url,
            "api_key": None,
            "timeout_seconds": response.llm_provider.timeout_seconds,
            "model_management_url": response.llm_provider.model_management_url,
            "stream_first_token_timeout_seconds": response.llm_provider.stream_first_token_timeout_seconds,
            "stream_inter_chunk_timeout_seconds": response.llm_provider.stream_inter_chunk_timeout_seconds,
        },
        "chat_streaming": response.chat_streaming.model_dump(),
        "logging": response.logging.model_dump(),
        "auth": {
            "access_session_expire_seconds": response.auth.access_session_expire_seconds,
        },
        "media": {
            "client_image_resize_policy": response.media.client_image_resize_policy,
            "client_image_resize_max_side_px": response.media.client_image_resize_max_side_px,
            "client_image_resize_max_bytes": response.media.client_image_resize_max_bytes,
            "client_image_resize_avif_quality_ratio": response.media.client_image_resize_avif_quality_ratio,
            "small_image_quality_threshold_bytes": response.media.small_image_quality_threshold_bytes,
            "small_image_quality": response.media.small_image_quality,
            "message_text_max_bytes": response.media.message_text_max_bytes,
        },
        "export": response.export.model_dump(),
        "model_selector": response.model_selector.model_dump(),
    }
    return UpdateSystemConfigInternalRequest.model_validate(payload)


def _fetch_server_config(client: CLIAPIClientInterface) -> Any:
    from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse

    response = client.request_model(
        "GET",
        f"{APIPrefix.API}/admin{APIRoute.ADMIN_SETTINGS}",
        response_model=SystemSettingsResponse,
    )
    return _response_to_update_request(response)


def dump_server_config_json(value: dict[str, Any]) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)


def coerce_server_config_json_value(raw_value: str) -> Any:
    try:
        return json.loads(raw_value)
    except json.JSONDecodeError:
        return raw_value


def _is_json_object(value: object) -> TypeGuard[dict[str, Any]]:
    return isinstance(value, dict)


def set_server_config_nested_value(payload: dict[str, Any], dotted_key: str, value: Any) -> dict[str, Any]:
    keys = dotted_key.split(".")
    if not keys:
        raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Invalid config key: {dotted_key}")

    cursor = payload
    for key in keys[:-1]:
        next_value = cursor.get(key)
        if not _is_json_object(next_value):
            raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown config key: {dotted_key}")
        cursor = next_value

    leaf_key = keys[-1]
    if leaf_key not in cursor:
        raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown config key: {dotted_key}")
    cursor[leaf_key] = value
    return payload


class ShowServerConfigCommand(BaseCommand):
    """Show runtime server configuration."""

    name = "show"
    help = "Show runtime server configuration from the server"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        return None

    def handle(self, args: argparse.Namespace) -> bool:
        del args
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            config = _fetch_server_config(client)
        except AppException as exc:
            print_cli_error(exc, title="Server Config Show Failed")
            return False

        rich_console.print_plain(dump_server_config_json(config.model_dump(mode="json", exclude_none=True)))
        return True


class SetServerConfigCommand(BaseCommand):
    """Update a single runtime server configuration key."""

    name = "set"
    help = "Set one runtime server configuration key"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("key", type=str, help="Dotted config key")
        parser.add_argument("value", type=str, help="JSON value or plain string")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            current_config = _fetch_server_config(client)
            payload = current_config.model_dump(mode="json", exclude_none=True)
            updated_payload = set_server_config_nested_value(
                payload, args.key, coerce_server_config_json_value(args.value)
            )
            from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
            from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse

            request_model = UpdateSystemConfigInternalRequest.model_validate(updated_payload)
            response = client.request_model(
                "PUT",
                f"{APIPrefix.API}/admin{APIRoute.ADMIN_SETTINGS_INTERNAL}",
                response_model=SystemSettingsResponse,
                json_body=request_model.model_dump(mode="json", exclude_none=True),
            )
        except AppException as exc:
            print_cli_error(exc, title="Server Config Update Failed")
            return False

        rich_console.print_success("Updated server runtime configuration.")
        normalized_response = _response_to_update_request(response)
        rich_console.print_table_row(
            args.key, json.dumps(coerce_server_config_json_value(args.value), ensure_ascii=False)
        )
        if response.llm_provider.api_key == "***":
            rich_console.print_warning("Existing provider API key remained masked in the response.")
        rich_console.print_plain(
            dump_server_config_json(normalized_response.model_dump(mode="json", exclude_none=True))
        )
        return True


class ExportServerConfigCommand(BaseCommand):
    """Export runtime server configuration."""

    name = "export"
    help = "Export runtime server configuration as JSON"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--output", type=str, default=None, help="Output file path")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            config = _fetch_server_config(client)
            content = dump_server_config_json(config.model_dump(mode="json", exclude_none=True))
            if args.output:
                Path(args.output).write_text(content + "\n", encoding="utf-8")
                rich_console.print_success(f"Exported server runtime configuration to {args.output}.")
            else:
                rich_console.print_plain(content)
        except (AppException, OSError) as exc:
            error = (
                exc
                if isinstance(exc, AppException)
                else AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    message=str(exc),
                )
            )
            print_cli_error(error, title="Server Config Export Failed")
            return False
        return True


class ImportServerConfigCommand(BaseCommand):
    """Import runtime server configuration."""

    name = "import"
    help = "Import runtime server configuration from JSON"
    requires_database = False

    def add_arguments(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("input", type=str, help="Input JSON file path")

    def handle(self, args: argparse.Namespace) -> bool:
        try:
            auth_state = require_authenticated_auth_state()
            client = create_api_client(auth_state)
            raw_payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
            from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
            from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse

            request_model = UpdateSystemConfigInternalRequest.model_validate(raw_payload)
            client.request_model(
                "PUT",
                f"{APIPrefix.API}/admin{APIRoute.ADMIN_SETTINGS_INTERNAL}",
                response_model=SystemSettingsResponse,
                json_body=request_model.model_dump(mode="json", exclude_none=True),
            )
        except (AppException, OSError, json.JSONDecodeError) as exc:
            error = (
                exc
                if isinstance(exc, AppException)
                else AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    message=str(exc),
                )
            )
            print_cli_error(error, title="Server Config Import Failed")
            return False

        rich_console.print_success("Imported server runtime configuration.")
        return True


class ServerConfigCommands(BaseCommandGroup):
    """Runtime server configuration commands."""

    name = "server-config"
    help = "Runtime server configuration commands"
    commands = {
        "show": ShowServerConfigCommand,
        "set": SetServerConfigCommand,
        "export": ExportServerConfigCommand,
        "import": ImportServerConfigCommand,
    }

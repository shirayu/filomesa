import json
from argparse import Namespace
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from filomesa.presentation.cli import server_config as server_config_cli
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.cli.server_config import (
    ExportServerConfigCommand,
    ImportServerConfigCommand,
    SetServerConfigCommand,
    ShowServerConfigCommand,
    set_server_config_nested_value,
)
from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
from filomesa.presentation.schemas.responses.admin import SystemSettingsResponse
from tests.factories import validate_json_object


class StubServerConfigClient:
    def __init__(self, response: SystemSettingsResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_model(self, method: str, path: str, **kwargs: object) -> SystemSettingsResponse:
        self.calls.append((method, path, dict(kwargs)))
        return self.response


def _sample_response(*, api_key: str | None = None) -> SystemSettingsResponse:
    return SystemSettingsResponse.model_validate(
        {
            "cors": {
                "origins": ["http://localhost:3000"],
                "credentials": True,
                "methods": ["GET", "POST"],
                "headers": ["Authorization", "Content-Type"],
            },
            "logging": {"level": "INFO", "format": "json"},
            "llm_provider": {
                "provider_type": "openai_compatible",
                "base_url": "http://llama-swap:8000/v1",
                "api_key": api_key,
                "timeout_seconds": 30,
                "model_management_url": "http://llama-swap:8000",
                "stream_first_token_timeout_seconds": 42,
                "stream_inter_chunk_timeout_seconds": 7,
            },
            "chat_streaming": {
                "abort_persist_timeout_seconds": 5,
            },
            "database": {
                "drivername": "postgresql+asyncpg",
                "host": "localhost",
                "port": 5432,
                "database": "filomesa",
            },
            "auth": {
                "access_session_expire_seconds": 7200,
                "refresh_token_expire_seconds": 2_592_000,
                "cookie_secure": True,
                "cookie_same_site": "lax",
                "cookie_domain": None,
            },
            "security": {
                "x_content_type_options": "nosniff",
                "referrer_policy": "no-referrer",
                "content_security_policy": "default-src 'self'",
            },
            "media": {
                "client_image_resize_policy": "required",
                "client_image_resize_max_side_px": 1234,
                "client_image_resize_max_bytes": 456789,
                "client_image_resize_avif_quality_ratio": 0.64,
                "small_image_quality_threshold_bytes": 222333,
                "small_image_quality": 83,
                "message_text_max_bytes": 2222,
            },
            "maintenance": {
                "enabled": True,
                "shutdown_grace_seconds": 30,
                "export_job_heartbeat_interval_seconds": 30,
                "export_job_stale_after_seconds": 180,
                "image_transformer": {
                    "max_workers": 4,
                    "queue_limit": 100,
                    "acquire_timeout": 5.0,
                    "transform_timeout": 30.0,
                },
                "password_hasher": {
                    "max_workers": 4,
                    "queue_limit": 100,
                    "acquire_timeout": 5.0,
                    "call_timeout": 5.0,
                },
                "cleanup_old_sessions": {
                    "enabled": True,
                    "interval_seconds": 3600,
                    "startup_delay_seconds": 60,
                    "timeout_seconds": 300,
                    "batch_limit": 100,
                    "retention_days": 30,
                },
                "cleanup_expired_pending_media": {
                    "enabled": True,
                    "interval_seconds": 3600,
                    "startup_delay_seconds": 60,
                    "timeout_seconds": 300,
                    "pending_retention_seconds": 3600,
                    "page_limit": 100,
                    "expired_pending_warning_threshold": 1000,
                },
                "scan_media_integrity": {
                    "enabled": True,
                    "interval_seconds": 3600,
                    "startup_delay_seconds": 60,
                    "timeout_seconds": 300,
                    "scan_max_pages": 10,
                    "page_limit": 100,
                },
                "cleanup_orphaned_media": {
                    "enabled": True,
                    "interval_seconds": 3600,
                    "startup_delay_seconds": 60,
                    "timeout_seconds": 300,
                    "candidate_page_limit": 100,
                    "claim_batch_limit": 200,
                    "claim_retry_seconds": 900,
                    "orphaned_warning_threshold": 500,
                },
                "cleanup_expired_temporary_assets": {
                    "enabled": True,
                    "interval_seconds": 3600,
                    "startup_delay_seconds": 60,
                    "timeout_seconds": 300,
                    "batch_size": 100,
                },
                "cleanup_expired_browser_check_users": {
                    "enabled": True,
                    "interval_seconds": 14400,
                    "startup_delay_seconds": 180,
                    "timeout_seconds": 600,
                    "batch_size": 100,
                },
                "cleanup_expired_runtime_records": {
                    "enabled": False,
                    "interval_seconds": 3600,
                    "startup_delay_seconds": 240,
                    "timeout_seconds": 300,
                    "batch_limit": 500,
                    "device_info_retention_days": None,
                    "model_lease_retention_days": None,
                    "auth_session_retention_days": None,
                },
                "model_lease_scheduler": {
                    "enabled": True,
                    "interval_seconds": 60,
                    "startup_delay_seconds": 10,
                    "timeout_seconds": 30,
                },
            },
        }
    )


def _auth_state() -> CLIAuthState:
    return CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})


def _return_server_config_client(auth_state: CLIAuthState, client: StubServerConfigClient) -> StubServerConfigClient:
    del auth_state
    return client


def _server_config_client_factory(client: StubServerConfigClient) -> Callable[[CLIAuthState], StubServerConfigClient]:
    def _create_api_client(auth_state: CLIAuthState) -> StubServerConfigClient:
        return _return_server_config_client(auth_state, client)

    return _create_api_client


def _raise_require_auth_error() -> CLIAuthState:
    raise server_config_cli.AppException(server_config_cli.ValidationErrorCode.FIELD_INVALID, "boom")


def test_server_config_show_prints_remote_config(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response())
    console = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "rich_console", console)

    assert ShowServerConfigCommand().handle(Namespace()) is True
    assert client.calls == [("GET", "/api/admin/settings", {"response_model": SystemSettingsResponse})]
    printed = console.print_plain.call_args.args[0]
    assert '"cors"' in printed
    assert '"api_key"' not in printed
    assert "password" not in printed
    assert '"database"' not in printed


def test_server_config_show_reports_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    print_cli_error = MagicMock()

    monkeypatch.setattr(
        server_config_cli,
        "require_authenticated_auth_state",
        _raise_require_auth_error,
    )
    monkeypatch.setattr(server_config_cli, "print_cli_error", print_cli_error)

    assert ShowServerConfigCommand().handle(Namespace()) is False
    print_cli_error.assert_called_once()


def test_server_config_set_updates_nested_value_and_warns_for_masked_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response(api_key="***"))
    console = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "rich_console", console)

    assert SetServerConfigCommand().handle(Namespace(key="logging.level", value='"DEBUG"')) is True
    put_call = client.calls[1]
    payload = validate_json_object(validate_json_object(put_call[2])["json_body"])
    assert put_call[0:2] == ("PUT", "/api/admin/settings/internal/full")
    assert payload["logging"]["level"] == "DEBUG"
    assert payload["cors"]["methods"] == ["GET", "POST"]
    assert payload["cors"]["headers"] == ["Authorization", "Content-Type"]
    assert payload["llm_provider"]["stream_first_token_timeout_seconds"] == 42
    assert payload["llm_provider"]["stream_inter_chunk_timeout_seconds"] == 7
    assert payload["media"]["client_image_resize_max_side_px"] == 1234
    console.print_warning.assert_called_once()
    console.print_table_row.assert_called_once_with("logging.level", '"DEBUG"')


def test_server_config_set_reports_unknown_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response())
    print_cli_error = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "print_cli_error", print_cli_error)

    assert SetServerConfigCommand().handle(Namespace(key="database.url", value='"x"')) is False
    print_cli_error.assert_called_once()


def test_server_config_set_accepts_plain_string_values(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response())
    console = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "rich_console", console)

    assert SetServerConfigCommand().handle(Namespace(key="logging.level", value="TRACE")) is True
    assert validate_json_object(validate_json_object(client.calls[1][2])["json_body"])["logging"]["level"] == "TRACE"
    console.print_warning.assert_not_called()


def test_server_config_set_reports_missing_leaf_key(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response())
    print_cli_error = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "print_cli_error", print_cli_error)

    assert SetServerConfigCommand().handle(Namespace(key="logging.missing", value='"x"')) is False
    print_cli_error.assert_called_once()


def test_server_config_nested_value_rejects_invalid_key_object() -> None:
    class EmptySplitKey(str):
        def split(self, sep: str | None = None, maxsplit: object = -1) -> list[str]:
            del sep, maxsplit
            return []

    with pytest.raises(server_config_cli.AppException) as exc_info:
        set_server_config_nested_value({"logging": {"level": "INFO"}}, EmptySplitKey("logging.level"), "DEBUG")

    assert exc_info.value.error_code == server_config_cli.ValidationErrorCode.FIELD_INVALID


def test_server_config_export_writes_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response())
    console = MagicMock()
    output_path = tmp_path / "server_config.json"

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "rich_console", console)

    assert ExportServerConfigCommand().handle(Namespace(output=str(output_path))) is True
    exported = json.loads(output_path.read_text(encoding="utf-8"))
    assert exported["logging"]["level"] == "INFO"
    assert "database" not in exported
    assert "password" not in output_path.read_text(encoding="utf-8")


def test_server_config_export_prints_stdout_when_output_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response())
    console = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "rich_console", console)

    assert ExportServerConfigCommand().handle(Namespace(output=None)) is True
    console.print_plain.assert_called_once()
    assert "password" not in console.print_plain.call_args.args[0]


def test_server_config_export_reports_os_error(monkeypatch: pytest.MonkeyPatch) -> None:
    client = StubServerConfigClient(_sample_response())
    print_cli_error = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))

    def _raise_write_text(self: Path, content: str, encoding: str | None = None) -> int:
        del self, content, encoding
        raise OSError("disk full")

    monkeypatch.setattr(
        server_config_cli.Path,
        "write_text",
        _raise_write_text,
    )
    monkeypatch.setattr(server_config_cli, "print_cli_error", print_cli_error)

    assert ExportServerConfigCommand().handle(Namespace(output="/nonexistent/server-config.json")) is False
    print_cli_error.assert_called_once()


def test_server_config_import_reads_file_and_updates_remote(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    request = UpdateSystemConfigInternalRequest.model_validate(
        {
            "cors": {"origins": ["http://localhost:3000"], "credentials": True},
            "security_headers": {
                "x_content_type_options": "nosniff",
                "referrer_policy": "same-origin",
                "content_security_policy": "default-src 'self'",
            },
            "llm_provider": {
                "provider_type": "openai_compatible",
                "base_url": "http://llama-swap:8000/v1",
                "api_key": None,
                "timeout_seconds": 30,
                "model_management_url": "http://llama-swap:8000",
            },
            "logging": {"level": "DEBUG", "format": "json"},
            "auth": {
                "access_session_expire_seconds": 7200,
            },
            "export": {
                "zip_max_sessions": 30,
                "zip_max_media_total_bytes": 524288000,
                "zip_import_max_archive_bytes": 104857600,
                "zip_import_max_uncompressed_bytes": 524288000,
                "zip_import_max_members": 1000,
                "export_job_retention_seconds": 86400,
                "export_job_max_archive_bytes": 2147483648,
            },
        }
    )
    input_path = tmp_path / "import.json"
    input_path.write_text(json.dumps(request.model_dump(mode="json", exclude_none=True)), encoding="utf-8")
    client = StubServerConfigClient(_sample_response())
    console = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "rich_console", console)

    assert ImportServerConfigCommand().handle(Namespace(input=str(input_path))) is True
    put_call = client.calls[0]
    assert put_call[0:2] == ("PUT", "/api/admin/settings/internal/full")
    assert validate_json_object(validate_json_object(put_call[2])["json_body"])["logging"]["level"] == "DEBUG"


def test_server_config_import_reports_invalid_json(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    input_path = tmp_path / "broken.json"
    input_path.write_text("{broken", encoding="utf-8")
    client = StubServerConfigClient(_sample_response())
    print_cli_error = MagicMock()

    monkeypatch.setattr(server_config_cli, "require_authenticated_auth_state", _auth_state)
    monkeypatch.setattr(server_config_cli, "create_api_client", _server_config_client_factory(client))
    monkeypatch.setattr(server_config_cli, "print_cli_error", print_cli_error)

    assert ImportServerConfigCommand().handle(Namespace(input=str(input_path))) is False
    print_cli_error.assert_called_once()

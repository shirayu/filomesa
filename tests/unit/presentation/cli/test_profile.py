from pathlib import Path
from stat import S_IMODE
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli.auth_state import (
    CLIAuthKind,
    CLIAuthState,
    FileCLIAuthStore,
    validate_auth_state_consistency,
)
from filomesa.presentation.cli.settings import CLISettings, FileCLISettingsStore


def test_file_cli_auth_store_save_and_load(tmp_path: Path) -> None:
    auth_path = tmp_path / "cli" / "cli_auth.json"
    store = FileCLIAuthStore(auth_path=auth_path)
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})

    store.save(state)

    loaded = store.load()

    assert loaded is not None
    assert str(loaded.server_url) == str(state.server_url)
    assert loaded.api_key == state.api_key
    assert auth_path.exists()


def test_file_cli_auth_store_clear_removes_file(tmp_path: Path) -> None:
    auth_path = tmp_path / "cli" / "cli_auth.json"
    store = FileCLIAuthStore(auth_path=auth_path)
    store.save(CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"}))

    store.clear()

    assert not auth_path.exists()


def test_file_cli_auth_store_default_path_uses_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", "/nonexistent/filomesa-config")

    assert FileCLIAuthStore.default_auth_path() == Path("/nonexistent/filomesa-config/filomesa/cli_auth.json")


def test_cli_auth_state_rejects_legacy_access_token_credentials() -> None:
    with pytest.raises(AppException, match="access_token credentials are no longer supported"):
        CLIAuthState.from_payload({"server_url": "http://127.0.0.1:8000", "access_token": "token-123"})


def test_file_cli_auth_store_rejects_legacy_access_token_file(tmp_path: Path) -> None:
    auth_path = tmp_path / "cli" / "cli_auth.json"
    auth_path.parent.mkdir(parents=True, exist_ok=True)
    auth_path.write_text(
        '{"server_url": "http://127.0.0.1:8000", "access_token": "token-123"}',
        encoding="utf-8",
    )
    store = FileCLIAuthStore(auth_path=auth_path)

    with pytest.raises(AppException) as exc_info:
        store.load()

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_cli_auth_state_infers_api_key_credential_type() -> None:
    state = CLIAuthState.from_payload({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})

    assert state.credential_type == CLIAuthKind.API_KEY
    assert state.auth_value == "lp_test_key"


def test_cli_auth_state_supports_api_key_credentials() -> None:
    state = CLIAuthState.from_payload(
        {
            "server_url": "http://127.0.0.1:8000",
            "credential_type": "api_key",
            "api_key": "lp_test_key",
        }
    )

    assert state.credential_type == CLIAuthKind.API_KEY
    assert state.auth_value == "lp_test_key"


def test_cli_auth_state_normalize_payload_passes_through_non_dict() -> None:
    """normalize_payload should return non-dict inputs unchanged (Pydantic handles the error)."""
    import pydantic

    with pytest.raises(pydantic.ValidationError):
        CLIAuthState.model_validate("not-a-dict")


def test_cli_auth_state_model_validate_rejects_access_token_in_dict() -> None:
    """model_validate with access_token in payload should raise AppException via normalize_payload."""
    with pytest.raises(AppException, match="access_token credentials are no longer supported"):
        CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "access_token": "token-123"})


def test_validate_auth_state_consistency_rejects_missing_api_key_for_api_key_kind() -> None:
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "credential_type": CLIAuthKind.API_KEY})

    with pytest.raises(AppException) as exc_info:
        validate_auth_state_consistency(state)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert exc_info.value.message == "credential_type api_key requires api_key"


@pytest.mark.parametrize(
    ("state", "expected_message"),
    [
        (
            CLIAuthState.model_construct(
                server_url="http://127.0.0.1:8000",
                credential_type=None,
                api_key="lp_test_key",
            ),
            "saved credential requires credential_type",
        ),
    ],
)
def test_validate_auth_state_consistency_rejects_invalid_states(state: CLIAuthState, expected_message: str) -> None:
    with pytest.raises(AppException) as exc_info:
        validate_auth_state_consistency(state)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert exc_info.value.message == expected_message


def test_file_cli_auth_store_rejects_invalid_json(tmp_path: Path) -> None:
    auth_path = tmp_path / "cli" / "cli_auth.json"
    auth_path.parent.mkdir(parents=True, exist_ok=True)
    auth_path.write_text("{broken", encoding="utf-8")
    store = FileCLIAuthStore(auth_path=auth_path)

    with pytest.raises(AppException) as exc_info:
        store.load()

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_file_cli_auth_store_rejects_non_object_payload(tmp_path: Path) -> None:
    auth_path = tmp_path / "cli" / "cli_auth.json"
    auth_path.parent.mkdir(parents=True, exist_ok=True)
    auth_path.write_text('["bad"]', encoding="utf-8")
    store = FileCLIAuthStore(auth_path=auth_path)

    with pytest.raises(AppException) as exc_info:
        store.load()

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_file_cli_auth_store_writes_private_permissions(tmp_path: Path) -> None:
    auth_path = tmp_path / "cli" / "cli_auth.json"
    store = FileCLIAuthStore(auth_path=auth_path)
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})

    store.save(state)

    assert S_IMODE(auth_path.stat().st_mode) == 0o600


def test_file_cli_auth_store_save_closes_fd_when_fdopen_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    auth_path = Path("unused-cli-auth.json")
    store = FileCLIAuthStore(auth_path=auth_path)
    state = CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})
    open_fd = MagicMock(return_value=123)
    close_fd = MagicMock()
    monkeypatch.setattr("filomesa.presentation.cli.auth_state.os.open", open_fd)
    monkeypatch.setattr(
        "filomesa.presentation.cli.auth_state.os.fdopen", MagicMock(side_effect=RuntimeError("fdopen failed"))
    )
    monkeypatch.setattr("filomesa.presentation.cli.auth_state.os.close", close_fd)

    with pytest.raises(RuntimeError, match="fdopen failed"):
        store.save(state)

    open_fd.assert_called_once()
    close_fd.assert_called_once_with(123)


def test_file_cli_settings_store_save_and_load(tmp_path: Path) -> None:
    settings_path = tmp_path / "cli" / "cli_settings.json"
    store = FileCLISettingsStore(settings_path=settings_path)
    settings = CLISettings.model_validate({"output_format": "json", "default_temp_mode": True})

    store.save(settings)

    assert store.load() == settings


def test_file_cli_settings_store_default_path_uses_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", "/nonexistent/filomesa-config")

    assert FileCLISettingsStore.default_settings_path() == Path(
        "/nonexistent/filomesa-config/filomesa/cli_settings.json"
    )


def test_file_cli_settings_store_rejects_non_object_payload(tmp_path: Path) -> None:
    settings_path = tmp_path / "cli" / "cli_settings.json"
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text('["bad"]', encoding="utf-8")
    store = FileCLISettingsStore(settings_path=settings_path)

    with pytest.raises(AppException) as exc_info:
        store.load()

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_cli_settings_rejects_default_model_with_surrounding_whitespace() -> None:
    with pytest.raises(AppException) as exc_info:
        CLISettings.model_validate({"default_model": " mini "})

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.parametrize("aliases", [{"": "openai/gpt-4.1-mini"}, {"openai/gpt-4.1": "openai/gpt-4.1-mini"}])
def test_cli_settings_rejects_invalid_alias_names(aliases: dict[str, str]) -> None:
    with pytest.raises(AppException) as exc_info:
        CLISettings.model_validate({"model_aliases": aliases})

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_cli_settings_rejects_alias_target_with_surrounding_whitespace() -> None:
    with pytest.raises(AppException) as exc_info:
        CLISettings.model_validate({"model_aliases": {"mini": " openai/gpt-4.1-mini "}})

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_file_cli_settings_store_save_closes_fd_when_fdopen_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_path = tmp_path / "cli" / "cli_settings.json"
    store = FileCLISettingsStore(settings_path=settings_path)
    settings = CLISettings.model_validate({"output_format": "json"})
    closed_fds: list[int] = []

    def fail_fdopen(fd: int, mode: str):
        del mode
        raise RuntimeError(f"fdopen failed for {fd}")

    def record_close(fd: int) -> None:
        closed_fds.append(fd)

    monkeypatch.setattr("filomesa.presentation.cli.settings.os.fdopen", fail_fdopen)
    monkeypatch.setattr("filomesa.presentation.cli.settings.os.close", record_close)

    with pytest.raises(RuntimeError, match="fdopen failed"):
        store.save(settings)

    assert closed_fds


def test_file_cli_settings_store_save_ignores_close_oserror(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    settings_path = tmp_path / "cli" / "cli_settings.json"
    store = FileCLISettingsStore(settings_path=settings_path)
    settings = CLISettings.model_validate({"output_format": "json"})

    def fail_fdopen(fd: int, mode: str):
        del fd, mode
        raise RuntimeError("fdopen failed")

    def fail_close(fd: int) -> None:
        del fd
        raise OSError("already closed")

    monkeypatch.setattr("filomesa.presentation.cli.settings.os.fdopen", fail_fdopen)
    monkeypatch.setattr("filomesa.presentation.cli.settings.os.close", fail_close)

    with pytest.raises(RuntimeError, match="fdopen failed"):
        store.save(settings)


def test_file_cli_settings_store_clear_removes_file(tmp_path: Path) -> None:
    settings_path = tmp_path / "cli" / "cli_settings.json"
    store = FileCLISettingsStore(settings_path=settings_path)
    store.save(CLISettings.model_validate({"output_format": "json"}))

    store.clear()

    assert not settings_path.exists()


def test_file_cli_settings_store_clear_ignores_missing_file(tmp_path: Path) -> None:
    store = FileCLISettingsStore(settings_path=tmp_path / "cli" / "missing.json")

    store.clear()

    assert not store.settings_path.exists()

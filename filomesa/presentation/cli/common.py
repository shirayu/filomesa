from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.console import rich_console
from filomesa.presentation.cli.api_client import APIClientConfig, CLIAPIClientInterface, HTTPCLIAPIClient
from filomesa.presentation.cli.auth_state import CLIAuthState, CLIAuthStoreInterface, FileCLIAuthStore
from filomesa.presentation.cli.settings import CLISettings, CLISettingsStoreInterface, FileCLISettingsStore

SERVER_URL_REQUIRED_MESSAGE = (
    "Server URL is not configured. Run `filomesa config set-server --server ...` or `filomesa auth login --server ...`."
)


def create_auth_store() -> CLIAuthStoreInterface:
    """Create the default CLI auth store."""
    return FileCLIAuthStore()


def create_settings_store() -> CLISettingsStoreInterface:
    """Create the default CLI settings store."""
    return FileCLISettingsStore()


def load_auth_state(store: CLIAuthStoreInterface | None = None) -> CLIAuthState | None:
    """Load the persisted CLI auth state if it exists."""
    active_store = store or create_auth_store()
    return active_store.load()


def save_auth_state(state: CLIAuthState, store: CLIAuthStoreInterface | None = None) -> None:
    """Persist the active CLI auth state."""
    active_store = store or create_auth_store()
    active_store.save(state)


def load_cli_settings(store: CLISettingsStoreInterface | None = None) -> CLISettings | None:
    """Load persisted CLI-local settings if they exist."""
    active_store = store or create_settings_store()
    return active_store.load()


def save_cli_settings(settings: CLISettings, store: CLISettingsStoreInterface | None = None) -> None:
    """Persist CLI-local settings."""
    active_store = store or create_settings_store()
    active_store.save(settings)


def build_api_client_config(state: CLIAuthState, *, authenticated: bool = True) -> APIClientConfig:
    """Convert persisted auth state into API client configuration."""
    if state.server_url is None:
        raise AppException(
            ValidationErrorCode.FIELD_REQUIRED,
            message=SERVER_URL_REQUIRED_MESSAGE,
        )

    return APIClientConfig(
        server_url=str(state.server_url),
        credential_type=state.credential_type if authenticated else None,
        api_key=state.api_key if authenticated else None,
    )


def create_api_client(state: CLIAuthState, *, authenticated: bool = True) -> CLIAPIClientInterface:
    """Create an API client from persisted auth state."""
    return HTTPCLIAPIClient(build_api_client_config(state, authenticated=authenticated))


def require_server_auth_state(store: CLIAuthStoreInterface | None = None) -> CLIAuthState:
    """Load active auth state and ensure a server URL is configured."""
    state = load_auth_state(store)
    if state is None or state.server_url is None:
        raise AppException(
            ValidationErrorCode.FIELD_REQUIRED,
            message=SERVER_URL_REQUIRED_MESSAGE,
        )
    return state


def require_authenticated_auth_state(store: CLIAuthStoreInterface | None = None) -> CLIAuthState:
    """Load active auth state and ensure authentication is available."""
    state = require_server_auth_state(store)
    if state.auth_value is None:
        raise AppException(
            AuthErrorCode.TOKEN_MISSING,
            message="Not logged in. Run `filomesa auth login` and provide an API key.",
        )
    return state


def print_cli_error(error: AppException, *, title: str = "CLI Error") -> None:
    """Render a CLI-friendly error panel."""
    message = error.message or error.error_code.value
    if error.context.get("upgrade_required") is True:
        expected_version = error.context.get("expected_version")
        message = (
            f"{message} This CLI's runtime contract version does not match the server "
            f"(expected: {expected_version}). Upgrade the CLI before retrying."
        )
    rich_console.print_error(message, title=title)


def validate_auth_state_payload(payload: Mapping[str, Any]) -> CLIAuthState:
    """Validate CLI auth state payload and normalize validation issues."""
    try:
        return CLIAuthState.from_payload(dict(payload))
    except (ValidationError, AppException) as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message=str(exc),
        ) from exc


def validate_settings_payload(payload: Mapping[str, Any]) -> CLISettings:
    """Validate CLI settings payload and normalize validation issues."""
    try:
        return CLISettings.from_payload(dict(payload))
    except (ValidationError, AppException) as exc:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message=str(exc),
        ) from exc

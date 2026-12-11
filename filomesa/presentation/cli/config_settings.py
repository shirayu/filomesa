from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.cli.common import (
    create_api_client,
    validate_auth_state_payload,
    validate_settings_payload,
)
from filomesa.presentation.cli.settings import CLIConfigKey, CLISessionBehavior, CLISettings
from filomesa.presentation.constants import APIPrefix, APIRoute
from filomesa.presentation.schemas.responses.model_catalog import ListModelsResponse


def parse_boolean(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Invalid boolean value: {value}")


def normalize_cli_config_key(key: str | CLIConfigKey) -> CLIConfigKey:
    try:
        return key if isinstance(key, CLIConfigKey) else CLIConfigKey(key)
    except ValueError as exc:
        raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown config key: {key}") from exc


def resolve_cli_local_value(key: str | CLIConfigKey, auth_state: CLIAuthState | None, settings: CLISettings) -> str:
    normalized_key = normalize_cli_config_key(key)
    if normalized_key is CLIConfigKey.SERVER_URL:
        return str(auth_state.server_url) if auth_state and auth_state.server_url else "(not set)"
    if normalized_key is CLIConfigKey.OUTPUT_FORMAT:
        return settings.output_format.value
    if normalized_key is CLIConfigKey.DEFAULT_TEMP_MODE:
        return str(settings.default_temp_mode).lower()
    if normalized_key is CLIConfigKey.DEFAULT_SESSION_BEHAVIOR:
        return settings.default_session_behavior.value
    if normalized_key is CLIConfigKey.DEFAULT_MODEL:
        return settings.default_model or "(not set)"
    raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown config key: {normalized_key}")


def update_cli_local_value(
    key: str | CLIConfigKey,
    value: str,
    auth_state: CLIAuthState | None,
    settings: CLISettings,
    available_models: set[str] | None = None,
) -> tuple[CLIAuthState | None, CLISettings]:
    normalized_key = normalize_cli_config_key(key)
    current_auth = auth_state or CLIAuthState()
    if normalized_key is CLIConfigKey.SERVER_URL:
        updated_auth = validate_auth_state_payload(
            {
                "server_url": value,
                "credential_type": current_auth.credential_type,
                "api_key": current_auth.api_key,
            }
        )
        return updated_auth, settings
    if normalized_key is CLIConfigKey.OUTPUT_FORMAT:
        return auth_state, validate_settings_payload({**settings.model_dump(), "output_format": value})
    if normalized_key is CLIConfigKey.DEFAULT_TEMP_MODE:
        return auth_state, validate_settings_payload(
            {**settings.model_dump(), "default_temp_mode": parse_boolean(value)}
        )
    if normalized_key is CLIConfigKey.DEFAULT_SESSION_BEHAVIOR:
        return auth_state, validate_settings_payload(
            {**settings.model_dump(), "default_session_behavior": CLISessionBehavior(value)}
        )
    if normalized_key is CLIConfigKey.DEFAULT_MODEL:
        validate_saved_model_reference(value, settings, available_models or set())
        return auth_state, validate_settings_payload({**settings.model_dump(), "default_model": value})
    raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown config key: {normalized_key}")


def unset_cli_local_value(
    key: str | CLIConfigKey, auth_state: CLIAuthState | None, settings: CLISettings
) -> tuple[CLIAuthState | None, CLISettings]:
    normalized_key = normalize_cli_config_key(key)
    current_auth = auth_state or CLIAuthState()
    if normalized_key is CLIConfigKey.SERVER_URL:
        if auth_state is None:
            return None, settings
        updated_auth = validate_auth_state_payload(
            {
                "server_url": None,
                "credential_type": current_auth.credential_type,
                "api_key": current_auth.api_key,
            }
        )
        return updated_auth, settings
    if normalized_key is CLIConfigKey.OUTPUT_FORMAT:
        return auth_state, settings.model_copy(update={"output_format": CLISettings().output_format})
    if normalized_key is CLIConfigKey.DEFAULT_TEMP_MODE:
        return auth_state, settings.model_copy(update={"default_temp_mode": CLISettings().default_temp_mode})
    if normalized_key is CLIConfigKey.DEFAULT_SESSION_BEHAVIOR:
        return auth_state, settings.model_copy(
            update={"default_session_behavior": CLISettings().default_session_behavior}
        )
    if normalized_key is CLIConfigKey.DEFAULT_MODEL:
        return auth_state, settings.model_copy(update={"default_model": CLISettings().default_model})
    raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown config key: {normalized_key}")


def resolve_alias_value(alias: str, settings: CLISettings) -> str:
    model = settings.model_aliases.get(alias)
    if model is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown model alias: {alias}")
    return model


def set_alias_value(alias: str, model: str, settings: CLISettings, available_models: set[str]) -> CLISettings:
    aliases = {**settings.model_aliases, alias: model}
    updated = validate_settings_payload({**settings.model_dump(), "model_aliases": aliases})
    validate_model_identifier(model, available_models)
    return updated


def unset_alias_value(alias: str, settings: CLISettings) -> CLISettings:
    if alias not in settings.model_aliases:
        raise AppException(ValidationErrorCode.FIELD_INVALID, message=f"Unknown model alias: {alias}")
    aliases = dict(settings.model_aliases)
    aliases.pop(alias)
    return validate_settings_payload({**settings.model_dump(), "model_aliases": aliases})


def validate_saved_model_reference(value: str, settings: CLISettings, available_models: set[str]) -> None:
    resolved = settings.resolve_model_reference(value)
    if resolved is None:
        raise AppException(ValidationErrorCode.FIELD_INVALID, message="Model is required")
    validate_model_identifier(resolved, available_models)


def fetch_available_models(auth_state: CLIAuthState) -> set[str]:
    client = create_api_client(auth_state)
    response = client.request_model(
        "GET",
        f"{APIPrefix.API}{APIRoute.CHAT_MODELS}",
        response_model=ListModelsResponse,
    )
    return {item.id for item in response.models}


def validate_model_identifier(model: str, available_models: set[str]) -> None:
    if model not in available_models:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            message=f"Unknown model: {model}",
        )

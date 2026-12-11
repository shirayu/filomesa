from collections.abc import Callable
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.presentation.cli.config_settings import (
    resolve_alias_value,
    resolve_cli_local_value,
    unset_alias_value,
    unset_cli_local_value,
    update_cli_local_value,
    validate_saved_model_reference,
)
from filomesa.presentation.cli.settings import CLIConfigKey, CLISettings
from filomesa.presentation.schemas.responses.model_catalog import ListModelsResponse


def test_config_settings_resolve_default_model_reports_not_set() -> None:
    assert resolve_cli_local_value(CLIConfigKey.DEFAULT_MODEL, None, CLISettings()) == "(not set)"


def test_config_settings_reject_unknown_alias_lookup() -> None:
    with pytest.raises(AppException) as exc_info:
        resolve_alias_value("missing", CLISettings())

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_config_settings_reject_unknown_alias_unset() -> None:
    with pytest.raises(AppException) as exc_info:
        unset_alias_value("missing", CLISettings())

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_validate_saved_model_reference_rejects_unresolved_model() -> None:
    settings = MagicMock(spec=CLISettings)
    settings.resolve_model_reference.return_value = None

    with pytest.raises(AppException) as exc_info:
        validate_saved_model_reference("mini", settings, set())

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert "Model is required" in str(exc_info.value)


@pytest.mark.parametrize(
    ("func", "args"),
    [
        (resolve_cli_local_value, ("server_url", None, CLISettings())),
        (update_cli_local_value, ("server_url", "http://127.0.0.1:8000", None, CLISettings())),
        (unset_cli_local_value, ("server_url", None, CLISettings())),
    ],
)
def test_config_settings_defensive_unknown_normalized_key(
    monkeypatch: pytest.MonkeyPatch, func: Callable[..., object], args: tuple[object, ...]
) -> None:
    def _return_unknown_key(_key: object) -> object:
        return object()

    monkeypatch.setattr("filomesa.presentation.cli.config_settings.normalize_cli_config_key", _return_unknown_key)

    with pytest.raises(AppException) as exc_info:
        func(*args)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_fetch_available_models(monkeypatch: pytest.MonkeyPatch) -> None:
    from filomesa.presentation.cli.auth_state import CLIAuthState
    from filomesa.presentation.cli.config_settings import fetch_available_models

    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_item_1 = MagicMock()
    mock_item_1.id = "model-1"
    mock_item_2 = MagicMock()
    mock_item_2.id = "model-2"
    mock_response.models = [mock_item_1, mock_item_2]
    mock_client.request_model.return_value = mock_response

    def _mock_create_api_client(_state: object) -> MagicMock:
        return mock_client

    monkeypatch.setattr("filomesa.presentation.cli.config_settings.create_api_client", _mock_create_api_client)

    models = fetch_available_models(CLIAuthState())

    assert models == {"model-1", "model-2"}
    mock_client.request_model.assert_called_once()


@pytest.mark.parametrize(
    ("payload", "expected_availability"),
    [
        (
            {"models": [], "partial_errors": None, "availability": "no-active-provider"},
            ModelAvailability.NO_ACTIVE_PROVIDER,
        ),
        ({"models": [], "partial_errors": None, "availability": "no-models"}, ModelAvailability.NO_MODELS),
        (
            {"models": [], "partial_errors": ["openai: boom"], "availability": "partial-failure"},
            ModelAvailability.PARTIAL_FAILURE,
        ),
        (
            {"models": [], "partial_errors": None, "availability": "available"},
            ModelAvailability.AVAILABLE,
        ),
    ],
)
def test_list_models_response_parses_four_availability_states(
    payload: dict[str, object], expected_availability: ModelAvailability
) -> None:
    """Each known availability state parses."""
    response = ListModelsResponse.model_validate(payload)

    assert response.availability == expected_availability
    assert response.models == []
    assert response.partial_errors == payload["partial_errors"]


def test_list_models_response_rejects_missing_availability() -> None:
    with pytest.raises(ValidationError, match="availability"):
        ListModelsResponse.model_validate({"models": [], "partial_errors": None})

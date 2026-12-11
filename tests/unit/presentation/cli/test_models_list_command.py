from argparse import Namespace
from unittest.mock import MagicMock

import pytest

from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.model_identity import build_model_annotation_key, build_model_match_key
from filomesa.presentation.cli import models as models_cli
from filomesa.presentation.cli.auth_state import CLIAuthState
from filomesa.presentation.schemas.responses.model_catalog import ListModelsResponse


class StubModelsClient:
    def __init__(self, response: ListModelsResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, str, dict[str, object]]] = []

    def request_model(self, method: str, path: str, **kwargs: object) -> ListModelsResponse:
        self.calls.append((method, path, dict(kwargs)))
        return self.response


@pytest.fixture
def authenticated_profile() -> CLIAuthState:
    return CLIAuthState.model_validate({"server_url": "http://127.0.0.1:8000", "api_key": "lp_test_key"})


def test_models_list_prints_models(monkeypatch: pytest.MonkeyPatch, authenticated_profile: CLIAuthState) -> None:
    command = models_cli.ListModelsCommand()
    client = StubModelsClient(
        ListModelsResponse.model_validate(
            {
                "availability": "available",
                "models": [
                    {
                        "id": "openai/gpt-4.1",
                        "created": 0,
                        "object": "model",
                        "owned_by": "openai",
                        "provider": "openai",
                        "canonical_model_key": build_model_annotation_key("openai/gpt-4.1"),
                        "model_match_key": build_model_match_key("openai/gpt-4.1"),
                    },
                    {
                        "id": "local/mixtral",
                        "created": 0,
                        "object": "model",
                        "owned_by": "local",
                        "name": "Mixtral",
                        "provider": "local",
                        "canonical_model_key": build_model_annotation_key("local/mixtral"),
                        "model_match_key": build_model_match_key("local/mixtral"),
                    },
                ],
                "partial_errors": ["provider x timed out"],
            }
        )
    )
    console = MagicMock()

    monkeypatch.setattr(models_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_models_api_client(auth_state: CLIAuthState) -> StubModelsClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(models_cli, "create_api_client", _create_models_api_client)
    monkeypatch.setattr(models_cli, "rich_console", console)

    result = command.handle(Namespace())

    assert result is True
    assert client.calls == [("GET", "/api/models", {"response_model": ListModelsResponse})]
    console.print_header.assert_called_once()
    assert console.print_table_row.call_count == 2
    console.print_warning.assert_called_once_with("provider x timed out")


@pytest.mark.parametrize(
    ("availability_field", "expected_availability"),
    [
        ({"availability": "no-active-provider"}, ModelAvailability.NO_ACTIVE_PROVIDER),
        ({"availability": "no-models"}, ModelAvailability.NO_MODELS),
        ({"availability": "partial-failure"}, ModelAvailability.PARTIAL_FAILURE),
        ({"availability": "available"}, ModelAvailability.AVAILABLE),
    ],
)
def test_models_list_command_preserves_existing_fields_across_availability_states(
    monkeypatch: pytest.MonkeyPatch,
    authenticated_profile: CLIAuthState,
    availability_field: dict[str, str],
    expected_availability: ModelAvailability,
) -> None:
    """New CLI must keep existing `models`/`partial_errors` behavior no matter the availability value."""
    command = models_cli.ListModelsCommand()
    payload = {
        "models": [
            {
                "id": "openai/gpt-4.1",
                "created": 0,
                "object": "model",
                "owned_by": "openai",
                "provider": "openai",
                "canonical_model_key": build_model_annotation_key("openai/gpt-4.1"),
                "model_match_key": build_model_match_key("openai/gpt-4.1"),
            }
        ],
        "partial_errors": ["provider x timed out"],
        **availability_field,
    }
    client = StubModelsClient(ListModelsResponse.model_validate(payload))
    console = MagicMock()

    monkeypatch.setattr(models_cli, "require_authenticated_auth_state", lambda: authenticated_profile)

    def _create_models_api_client(auth_state: CLIAuthState) -> StubModelsClient:
        assert auth_state == authenticated_profile
        return client

    monkeypatch.setattr(models_cli, "create_api_client", _create_models_api_client)
    monkeypatch.setattr(models_cli, "rich_console", console)

    result = command.handle(Namespace())

    assert result is True
    assert client.response.availability == expected_availability
    assert client.response.models[0].id == "openai/gpt-4.1"
    assert client.response.partial_errors == ["provider x timed out"]
    console.print_table_row.assert_called_once()
    console.print_warning.assert_called_once_with("provider x timed out")

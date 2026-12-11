"""Bidirectional version-skew regression for `/api/models`.

Old client / new server: a test-only Pydantic parser fixed to the
pre-`availability` response shape reads back a real new-server serialized
payload. It does not declare `availability` and uses `extra="ignore"`, so it
proves the new field is safely ignorable and `models`/`partial_errors` are
preserved -- without importing or deriving from the current `ListModelsResponse`
implementation.

A response that omits `availability` is rejected by `ListModelsResponse`;
that is covered in `test_config_settings.py`.
"""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from pydantic import BaseModel

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_models import router as chat_models_router
from filomesa.presentation.dependencies.usecase_dependencies import get_list_models_usecase
from filomesa.usecase.chat import ListModelsUseCase, ListModelsUseCaseResponse
from tests.factories import make_http_test_client, validate_json_object


class PreAvailabilityModelResponse(BaseModel):
    """Frozen pre-change wire shape for a single model entry: only the fields an old client reads."""

    model_config = {"extra": "ignore"}

    id: str
    provider: str | None = None


class PreAvailabilityListModelsResponse(BaseModel):
    """Frozen pre-change `/api/models` response shape: no `availability` field, ignores unknown fields."""

    model_config = {"extra": "ignore"}

    models: list[PreAvailabilityModelResponse]
    partial_errors: list[str] | None = None


@pytest.fixture
def sample_models() -> list[Model]:
    return [
        Model(id="gpt-4", object="model", created=1234567890, owned_by="openai"),
        Model(id="gpt-3.5-turbo", object="model", created=1234567891, owned_by="openai"),
    ]


@pytest.fixture
def mock_list_models_usecase() -> AsyncMock:
    return AsyncMock(spec=ListModelsUseCase)


def _client(mock_list_models_usecase: AsyncMock, sample_user: User):
    app = FastAPI()
    app.include_router(chat_models_router)
    add_exception_handlers(app)

    async def override_current_user() -> User:
        return sample_user

    async def override_list_models_usecase() -> ListModelsUseCase:
        return mock_list_models_usecase

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[get_list_models_usecase] = override_list_models_usecase
    return make_http_test_client(app)


@pytest.mark.parametrize(
    "availability",
    [
        ModelAvailability.NO_ACTIVE_PROVIDER,
        ModelAvailability.NO_MODELS,
        ModelAvailability.PARTIAL_FAILURE,
        ModelAvailability.AVAILABLE,
    ],
)
def test_old_client_shape_ignores_new_availability_field_and_keeps_existing_fields(
    mock_list_models_usecase: AsyncMock,
    sample_user: User,
    sample_models: list[Model],
    availability: ModelAvailability,
) -> None:
    mock_list_models_usecase.execute.return_value = ListModelsUseCaseResponse(
        models=sample_models,
        partial_errors=["openai: boom"] if availability is ModelAvailability.PARTIAL_FAILURE else None,
        availability=availability,
    )
    client = _client(mock_list_models_usecase, sample_user)

    response = client.get("/api/models")
    assert response.status_code == 200
    payload = validate_json_object(response.json())
    assert "availability" in payload

    old_client_view = PreAvailabilityListModelsResponse.model_validate(payload)

    assert [m.id for m in old_client_view.models] == ["gpt-4", "gpt-3.5-turbo"]
    assert old_client_view.partial_errors == (
        ["openai: boom"] if availability is ModelAvailability.PARTIAL_FAILURE else None
    )
    assert not hasattr(old_client_view, "availability")

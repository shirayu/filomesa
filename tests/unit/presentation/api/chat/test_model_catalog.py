"""Tests for chat model catalog endpoints."""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_catalog import ModelCatalog, ModelCatalogItem
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_models import list_model_catalog
from filomesa.presentation.api.chat_models import router as chat_models_router
from filomesa.presentation.dependencies.usecase_dependencies import get_list_model_catalog_usecase
from filomesa.usecase.chat import ListModelCatalogUseCase, ListModelCatalogUseCaseResponse
from tests.factories import make_http_test_client, validate_json_object


class TestListModelCatalogEndpoint:
    """Test cases for the model catalog endpoint."""

    @pytest.fixture
    def mock_catalog_usecase(self) -> AsyncMock:
        return AsyncMock(spec=ListModelCatalogUseCase)

    @pytest.mark.asyncio
    async def test_list_model_catalog_success(self, mock_catalog_usecase: AsyncMock, sample_user: User) -> None:
        catalog = ModelCatalog(
            items=[
                ModelCatalogItem(
                    canonical_model_key="mk1:gpt-4o:aaaaaaaaaaaa",
                    model_match_key="mm1:gpt-4o",
                    display_name="gpt-4o",
                    available=True,
                )
            ]
        )
        mock_catalog_usecase.execute.return_value = ListModelCatalogUseCaseResponse(catalog=catalog)

        result = await list_model_catalog(sample_user, mock_catalog_usecase)

        assert result == catalog
        usecase_request = mock_catalog_usecase.execute.await_args[0][0]
        assert usecase_request.user_id == sample_user.id

    def test_list_model_catalog_api_format(self, mock_catalog_usecase: AsyncMock, sample_user: User) -> None:
        mock_catalog_usecase.execute.return_value = ListModelCatalogUseCaseResponse(
            catalog=ModelCatalog(
                items=[
                    ModelCatalogItem(
                        canonical_model_key="mk1:gpt-4o:aaaaaaaaaaaa",
                        model_match_key="mm1:gpt-4o",
                        display_name="gpt-4o",
                        available=True,
                    )
                ]
            )
        )

        app = FastAPI()
        app.include_router(chat_models_router)
        add_exception_handlers(app)

        async def override_current_user() -> User:
            return sample_user

        async def override_catalog_usecase() -> ListModelCatalogUseCase:
            return mock_catalog_usecase

        app.dependency_overrides[get_current_user] = override_current_user
        app.dependency_overrides[get_list_model_catalog_usecase] = override_catalog_usecase

        client = make_http_test_client(app)
        response = client.get("/api/models/catalog")
        assert response.status_code == 200
        payload = validate_json_object(response.json())
        assert payload["items"][0]["canonical_model_key"] == "mk1:gpt-4o:aaaaaaaaaaaa"
        assert payload["label_definitions"] == []
        assert payload["label_usage_counts"] == []
        assert payload["partial_errors"] == []

    @pytest.mark.asyncio
    async def test_list_model_catalog_rejects_user_without_id(self, mock_catalog_usecase: AsyncMock) -> None:
        user = User(username="testuser", email="test@example.com", role=UserRole.USER, is_active=True)

        with pytest.raises(AppException) as exc_info:
            await list_model_catalog(user, mock_catalog_usecase)

        assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
        mock_catalog_usecase.execute.assert_not_awaited()

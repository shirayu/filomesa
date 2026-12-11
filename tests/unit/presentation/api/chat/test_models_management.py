"""Tests for chat model load and unload endpoints."""

from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.presentation.api.chat_models import load_model, unload_model
from filomesa.presentation.schemas.requests.model_management import LoadModelRequest, UnloadModelRequest
from filomesa.usecase.chat import (
    LoadModelUseCase,
    LoadModelUseCaseRequest,
    LoadModelUseCaseResponse,
    UnloadModelUseCase,
    UnloadModelUseCaseRequest,
    UnloadModelUseCaseResponse,
)


class TestLoadModelEndpoint:
    """Tests for load_model endpoint."""

    @pytest.fixture
    def mock_load_model_usecase(self) -> AsyncMock:
        """Mock LoadModelUseCase."""
        return AsyncMock(spec=LoadModelUseCase)

    @pytest.mark.asyncio
    async def test_load_model_passes_model_id(self, mock_load_model_usecase: AsyncMock, sample_user: User) -> None:
        """Verify request model_id is forwarded to the use case."""
        mock_load_model_usecase.execute.return_value = LoadModelUseCaseResponse(success=True, model_id="mixtral")
        request_schema = LoadModelRequest(model_id="mixtral")

        response = await load_model(request_schema, sample_user, mock_load_model_usecase)

        assert response.success is True
        assert response.model_id == "mixtral"
        mock_load_model_usecase.execute.assert_awaited_once()
        usecase_request = mock_load_model_usecase.execute.await_args[0][0]
        assert isinstance(usecase_request, LoadModelUseCaseRequest)
        assert usecase_request.model_identifier == ModelIdentifier.parse("mixtral")

    @pytest.mark.asyncio
    async def test_load_model_rejects_invalid_model_id(
        self, mock_load_model_usecase: AsyncMock, sample_user: User
    ) -> None:
        """Invalid model references fail before invoking the use case."""
        with pytest.raises(AppException) as exc_info:
            await load_model(LoadModelRequest(model_id="provider/"), sample_user, mock_load_model_usecase)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        assert exc_info.value.context == {"field": "model_id"}
        mock_load_model_usecase.execute.assert_not_awaited()


class TestUnloadModelEndpoint:
    """Tests for unload_model endpoint."""

    @pytest.fixture
    def mock_unload_model_usecase(self) -> AsyncMock:
        """Mock UnloadModelUseCase."""
        return AsyncMock(spec=UnloadModelUseCase)

    @pytest.mark.asyncio
    async def test_unload_model_passes_model_id(self, mock_unload_model_usecase: AsyncMock, sample_user: User) -> None:
        """Verify request model_id is forwarded to the use case."""
        mock_unload_model_usecase.execute.return_value = UnloadModelUseCaseResponse(
            success=True, model_id="llama3", blocked_by_active_lease=False
        )
        request_schema = UnloadModelRequest(model_id="llama3")

        response = await unload_model(request_schema, sample_user, mock_unload_model_usecase)

        assert response.success is True
        assert response.model_id == "llama3"
        assert response.blocked_by_active_lease is False
        mock_unload_model_usecase.execute.assert_awaited_once()
        usecase_request = mock_unload_model_usecase.execute.await_args[0][0]
        assert isinstance(usecase_request, UnloadModelUseCaseRequest)
        assert usecase_request.model_identifier == ModelIdentifier.parse("llama3")

    @pytest.mark.asyncio
    async def test_unload_model_reports_blocked_by_active_lease(
        self, mock_unload_model_usecase: AsyncMock, sample_user: User
    ) -> None:
        """runtime-contract.json acquire-before-unload: the endpoint must surface the reject-without-call outcome."""
        mock_unload_model_usecase.execute.return_value = UnloadModelUseCaseResponse(
            success=False, model_id="llama3", blocked_by_active_lease=True
        )
        request_schema = UnloadModelRequest(model_id="llama3")

        response = await unload_model(request_schema, sample_user, mock_unload_model_usecase)

        assert response.success is False
        assert response.blocked_by_active_lease is True

    @pytest.mark.asyncio
    async def test_unload_model_rejects_invalid_model_id(
        self, mock_unload_model_usecase: AsyncMock, sample_user: User
    ) -> None:
        """Invalid model references fail before invoking the use case."""
        with pytest.raises(AppException) as exc_info:
            await unload_model(UnloadModelRequest(model_id="provider/"), sample_user, mock_unload_model_usecase)

        assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
        assert exc_info.value.context == {"field": "model_id"}
        mock_unload_model_usecase.execute.assert_not_awaited()

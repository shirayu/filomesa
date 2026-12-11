"""Tests for Chat Service Model Operations."""

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.openai import StubLLMProvider, StubOpenAIClient


class TestChatServiceModelOperations:
    """Test cases for ChatServiceImpl model operations."""

    @pytest.fixture
    def sample_model(self):
        """Sample model for testing."""
        return Model(
            id="gpt-4",
            object="model",
            created=1234567890,
            owned_by="openai",
        )

    @pytest.mark.asyncio
    async def test_get_available_models_success(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient, sample_model: Model
    ) -> None:
        """Test getting available models successfully."""
        openai_stub.models.set_response([sample_model])

        result = await chat_service.get_available_models()

        assert result == [sample_model]
        assert openai_stub.models.list_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_get_available_models_empty(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test getting available models when empty."""
        openai_stub.models.set_response([])

        result = await chat_service.get_available_models()

        assert result == []
        assert openai_stub.models.list_calls.call_count == 1

    @pytest.mark.asyncio
    async def test_get_available_models_failure(
        self, chat_service: ChatServiceImpl, openai_stub: StubOpenAIClient
    ) -> None:
        """Test getting available models failure."""
        openai_stub.models.set_side_effect(Exception("API Error"))

        with pytest.raises(AppException) as exc_info:
            await chat_service.get_available_models()

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
        assert exc_info.value.message is not None
        assert "Failed to list models" in exc_info.value.message

    @pytest.mark.asyncio
    async def test_get_available_models_aggregates_active_registry_providers(
        self, openai_stub: StubOpenAIClient, sample_model: Model
    ) -> None:
        registry = make_provider_registry()
        openai_stub.models.set_response([sample_model])
        registry.register("openai", StubLLMProvider(openai_stub))

        result = await ChatServiceImpl(registry).get_available_models()

        assert result == [sample_model]

"""Tests for chat model management endpoints."""

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_models import (
    _convert_model_response,
    _extract_provider_id,
    list_models,
)
from filomesa.presentation.api.chat_models import router as chat_models_router
from filomesa.presentation.dependencies.usecase_dependencies import get_list_models_usecase
from filomesa.usecase.chat import (
    ListModelsUseCase,
    ListModelsUseCaseResponse,
)
from tests.factories import make_http_test_client, validate_json_array, validate_json_object


class TestListModelsEndpoint:
    """Test cases for list models endpoint."""

    @pytest.fixture
    def mock_list_models_usecase(self) -> AsyncMock:
        """Mock list models use case."""
        return AsyncMock(spec=ListModelsUseCase)

    @pytest.fixture
    def sample_models(self) -> list[Model]:
        """Sample models for testing."""
        return [
            Model(
                id="gpt-4",
                object="model",
                created=1234567890,
                owned_by="openai",
            ),
            Model(
                id="gpt-3.5-turbo",
                object="model",
                created=1234567891,
                owned_by="openai",
            ),
        ]

    @pytest.mark.asyncio
    async def test_list_models_success(
        self, mock_list_models_usecase: AsyncMock, sample_user: User, sample_models: list[Model]
    ) -> None:
        """Test listing models successfully."""
        mock_list_models_usecase.execute.return_value = ListModelsUseCaseResponse(
            models=sample_models, availability=ModelAvailability.AVAILABLE
        )

        result = await list_models(sample_user, mock_list_models_usecase)

        assert len(result.models) == 2
        assert result.models[0].id == "gpt-4"
        assert result.models[1].id == "gpt-3.5-turbo"
        assert result.models[0].provider_id is None
        assert result.availability == ModelAvailability.AVAILABLE
        mock_list_models_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_models_empty(self, mock_list_models_usecase: AsyncMock, sample_user: User) -> None:
        """Test listing models when none available."""
        mock_list_models_usecase.execute.return_value = ListModelsUseCaseResponse(
            models=[], availability=ModelAvailability.NO_ACTIVE_PROVIDER
        )

        result = await list_models(sample_user, mock_list_models_usecase)

        assert result.models == []
        assert result.availability == ModelAvailability.NO_ACTIVE_PROVIDER
        mock_list_models_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_list_models_four_availability_states_map_through_to_serialized_response(
        self, mock_list_models_usecase: AsyncMock, sample_user: User, sample_models: list[Model]
    ) -> None:
        """Independent expected table: each usecase availability value must reach the API response unchanged.

        `partial_errors` and `availability` are asserted together so a state
        cannot collapse into the other's meaning.
        """
        cases: list[tuple[ModelAvailability, list[Model], list[str] | None]] = [
            (ModelAvailability.NO_ACTIVE_PROVIDER, [], None),
            (ModelAvailability.NO_MODELS, [], None),
            (ModelAvailability.PARTIAL_FAILURE, [], ["openai: boom"]),
            (ModelAvailability.PARTIAL_FAILURE, sample_models, ["openai: boom"]),
            (ModelAvailability.AVAILABLE, sample_models, None),
        ]
        for availability, models, partial_errors in cases:
            mock_list_models_usecase.execute.return_value = ListModelsUseCaseResponse(
                models=models, partial_errors=partial_errors, availability=availability
            )

            result = await list_models(sample_user, mock_list_models_usecase)

            assert result.availability == availability
            assert len(result.models) == len(models)
            assert result.partial_errors == partial_errors

    @pytest.mark.asyncio
    async def test_list_models_with_error(self, mock_list_models_usecase: AsyncMock, sample_user: User) -> None:
        """Test listing models with error."""
        mock_list_models_usecase.execute.side_effect = AppException(
            ServerErrorCode.INTERNAL_ERROR, "Failed to list models"
        )

        with pytest.raises(AppException) as exc_info:
            await list_models(sample_user, mock_list_models_usecase)

        assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR

    def test_list_models_api_format(
        self,
        mock_list_models_usecase: AsyncMock,
        sample_user: User,
        sample_models: list[Model],
    ) -> None:
        """Verify that GET /api/models response contains capabilities and does not contain is_vision_supported."""
        mock_list_models_usecase.execute.return_value = ListModelsUseCaseResponse(
            models=sample_models, availability=ModelAvailability.AVAILABLE
        )

        app = FastAPI()
        app.include_router(chat_models_router)
        add_exception_handlers(app)

        async def override_current_user() -> User:
            return sample_user

        async def override_list_models_usecase() -> ListModelsUseCase:
            return mock_list_models_usecase

        app.dependency_overrides[get_current_user] = override_current_user
        app.dependency_overrides[get_list_models_usecase] = override_list_models_usecase

        client = make_http_test_client(app)
        response = client.get("/api/models")
        assert response.status_code == 200
        payload = validate_json_object(response.json())

        assert "models" in payload
        assert payload["availability"] == "available"
        models_list = validate_json_array(payload["models"])
        assert len(models_list) == 2
        for model in models_list:
            assert "capabilities" in model
            assert model["capabilities"] == {
                "image_input": "unknown",
                "image_output": "unknown",
                "audio_input": "unknown",
                "audio_output": "unknown",
                "reasoning": "unknown",
                "reasoning_efforts": None,
                "decision_output": "unknown",
                "embeddings": "unknown",
            }
            assert model["canonical_model_key"].startswith("mk1:")
            assert model["model_match_key"].startswith("mm1:")
            assert "is_vision_supported" not in model

    def test_convert_model_response_fallback_dict(self) -> None:
        """_convert_model_response should fall back to dict() when model_dump is missing."""

        class _LegacyModel(dict[str, object]):
            def __init__(self) -> None:
                super().__init__()
                self.id = "provider/model-x"
                self.object = "model"
                self.created = 1234567890
                self.owned_by = "legacy"
                self.update(
                    {
                        "id": self.id,
                        "object": self.object,
                        "created": self.created,
                        "owned_by": self.owned_by,
                    }
                )

        response = _convert_model_response(_LegacyModel())  # pyright: ignore[reportArgumentType] - legacy boundary regression

        assert response.id == "provider/model-x"
        assert response.provider == "provider"
        assert response.provider_id is None
        assert response.owned_by == "legacy"
        assert response.canonical_model_key == "mk1:model-x:e159c4e35c8c"
        assert response.model_match_key == "mm1:model-x"

    def test_convert_model_response_propagates_model_family(self) -> None:
        """_convert_model_response should carry model_family from the source model."""
        source = Model(id="primary/gemma-4-31b/it:Q4_K_M", created=0, object="model", owned_by="test")
        source_with_family = source.model_copy(update={"model_family": "gemma-4-31b"})

        response = _convert_model_response(source_with_family)

        assert response.model_family == "gemma-4-31b"
        assert response.provider == "primary"
        assert response.provider_id is None
        assert response.canonical_model_key == "mk1:gemma-4-31b-it-q4_k_m:518f12383b82"
        assert response.model_match_key == "mm1:gemma-4-31b-it-q4_k_m"

    def test_convert_model_response_propagates_provider_id(self) -> None:
        """_convert_model_response should carry the explicit provider_id from the usecase."""
        source = Model(id="primary/gpt-4", created=0, object="model", owned_by="test")
        source_with_provider_id = source.model_copy(update={"provider_id": "primary"})

        response = _convert_model_response(source_with_provider_id)

        assert response.provider == "primary"
        assert response.provider_id == "primary"

    def test_convert_model_response_canonical_key_ignores_provider_prefix(self) -> None:
        """Canonical annotation identity should not include provider ID."""
        primary = _convert_model_response(Model(id="primary/gpt-4", created=0, object="model", owned_by="test"))
        backup = _convert_model_response(Model(id="backup/gpt-4", created=0, object="model", owned_by="test"))

        assert primary.canonical_model_key == backup.canonical_model_key
        assert primary.model_match_key == backup.model_match_key

    def test_convert_model_response_preserves_existing_keys_for_mapping_source(self) -> None:
        response = _convert_model_response(
            {  # pyright: ignore[reportArgumentType] - mapping boundary regression
                "id": "provider/model-x",
                "object": "model",
                "created": 1234567890,
                "owned_by": "legacy",
                "canonical_model_key": "mk1:model-x:aaaaaaaaaaaa",
                "model_match_key": "mm1:model-x",
            }
        )

        assert response.id == "provider/model-x"
        assert response.provider is None
        assert response.canonical_model_key == "mk1:model-x:aaaaaaaaaaaa"
        assert response.model_match_key == "mm1:model-x"

    def test_convert_model_response_model_family_none_when_absent(self) -> None:
        """_convert_model_response should set model_family to None when source lacks the field."""
        source = Model(id="gpt-4o", created=0, object="model", owned_by="openai")

        response = _convert_model_response(source)

        assert response.model_family is None
        assert response.provider is None

    def test_convert_model_response_sets_default_capabilities(self) -> None:
        """_convert_model_response should expose default unknown capabilities."""
        source = Model(id="gpt-4", created=0, object="model", owned_by="openai")

        response = _convert_model_response(source)

        assert response.capabilities.image_input == "unknown"
        assert response.capabilities.audio_input == "unknown"
        assert response.capabilities.audio_output == "unknown"
        assert "is_vision_supported" not in response.model_dump()

    def test_convert_model_response_uses_resolved_capabilities(self) -> None:
        """_convert_model_response should use capabilities supplied by the resolver."""
        source = Model(id="gpt-4", created=0, object="model", owned_by="openai")
        capabilities = ModelCapabilities(image_input=CapabilitySupport.UNSUPPORTED)

        response = _convert_model_response(source, capabilities)

        assert response.capabilities.image_input == CapabilitySupport.UNSUPPORTED

    def test_convert_model_response_propagates_resolved_context_window(self) -> None:
        """_convert_model_response should carry the usecase-resolved typed context-window fields."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_context = source.model_copy(
            update={"context_window_tokens": 32000, "context_window_source": "provider_reported"}
        )

        response = _convert_model_response(source_with_context)

        assert response.context_window_tokens == 32000
        assert response.context_window_source == "provider_reported"

    def test_convert_model_response_defaults_context_window_to_none(self) -> None:
        source = Model(id="gpt-4", created=0, object="model", owned_by="openai")

        response = _convert_model_response(source)

        assert response.context_window_tokens is None
        assert response.context_window_source is None
        assert response.input_limit_tokens is None
        assert response.input_limit_source is None

    def test_convert_model_response_drops_raw_upstream_context_length(self) -> None:
        """The raw llama-swap `context_length` extension must not leak into the public response."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_raw_extension = source.model_copy(update={"context_length": 32000})

        response = _convert_model_response(source_with_raw_extension)

        assert "context_length" not in response.model_dump()

    def test_convert_model_response_drops_raw_upstream_architecture_extension(self) -> None:
        """The raw llama-swap `architecture` extension must not leak into the public response."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_raw_extension = source.model_copy(update={"architecture": {"input_modalities": ["image"]}})

        response = _convert_model_response(source_with_raw_extension)

        assert response.model_dump()["capabilities"] != {"input_modalities": ["image"]}
        assert not hasattr(response, "architecture")

    def test_convert_model_response_drops_raw_llama_swap_metadata_and_publishes_reasoning_support(self) -> None:
        """Only normalized reasoning support may cross the model response boundary."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_metadata = source.model_copy(
            update={
                "architecture": {"input_modalities": ["text"]},
                "meta": {"llamaswap": {"reasoning_supported": True, "reasoning": "on"}},
                "capabilities": ModelCapabilities(reasoning=CapabilitySupport.SUPPORTED),
                "capability_resolution": {"provider_metadata_valid": True},
            }
        )

        response = _convert_model_response(source_with_metadata)

        payload = response.model_dump()
        assert response.capabilities.reasoning is CapabilitySupport.SUPPORTED
        assert "reasoning_mode" not in payload
        assert "meta" not in payload
        assert "architecture" not in payload
        assert "capability_resolution" not in payload

    def test_convert_model_response_publishes_typed_reasoning_efforts(self) -> None:
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_capabilities = source.model_copy(
            update={
                "capabilities": ModelCapabilities(
                    reasoning=CapabilitySupport.SUPPORTED,
                    reasoning_efforts=(ReasoningEffort.MINIMAL, ReasoningEffort.XHIGH),
                )
            }
        )

        response = _convert_model_response(source_with_capabilities)

        assert response.capabilities.reasoning_efforts == ("minimal", "xhigh")
        assert response.model_dump(mode="json")["capabilities"]["reasoning_efforts"] == ["minimal", "xhigh"]

    def test_convert_model_response_drops_raw_supported_parameters_extension(self) -> None:
        """The raw llama-swap `supported_parameters` extension must not leak into the public response."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_raw_extension = source.model_copy(update={"supported_parameters": ["temperature", "unknown"]})

        response = _convert_model_response(source_with_raw_extension)

        assert "supported_parameters" not in response.model_dump()

    def test_convert_model_response_publishes_typed_recommended_chat_params(self) -> None:
        """Typed recommended chat parameter fields are normalized onto the response."""
        from filomesa.domain.value_objects.chat_params import RecommendedChatParams

        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_metadata = source.model_copy(update={"meta": {"llamaswap": {"recommended_temperature": 0.5}}})

        response = _convert_model_response(source_with_metadata)

        assert response.recommended_chat_params == RecommendedChatParams(temperature=0.5)

    def test_convert_model_response_defaults_chat_parameter_fields_to_none(self) -> None:
        """Absent recommended chat parameter metadata normalizes to None, not empty defaults."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")

        response = _convert_model_response(source)

        assert response.recommended_chat_params is None

    def test_convert_model_response_uses_usecase_resolved_capabilities_on_model(self) -> None:
        """The usecase-resolved `capabilities` field on the model must be used over the raw declaration."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        resolved = ModelCapabilities(image_input=CapabilitySupport.SUPPORTED)
        source_with_resolved_capabilities = source.model_copy(update={"capabilities": resolved})

        response = _convert_model_response(source_with_resolved_capabilities)

        assert response.capabilities.image_input == CapabilitySupport.SUPPORTED

    def test_convert_model_response_treats_raw_dict_capabilities_extension_as_unresolved(self) -> None:
        """A raw provider `capabilities` dict (not a resolved ModelCapabilities) must not reach the response as-is."""
        source = Model(id="local/gpt-4", created=0, object="model", owned_by="test")
        source_with_raw_dict = source.model_copy(update={"capabilities": {"image_input": True}})

        response = _convert_model_response(source_with_raw_dict)

        assert response.capabilities.image_input == CapabilitySupport.UNKNOWN

    @pytest.mark.parametrize(
        ("model_id", "expected"),
        [
            ("openai/gpt-4", "openai"),
            ("openai/owner/gpt-4", "openai"),
            ("gpt-4", None),
        ],
    )
    def test_extract_provider_id(self, model_id: str, expected: str | None) -> None:
        """_extract_provider_id should parse provider prefix when present."""
        assert _extract_provider_id(model_id) == expected

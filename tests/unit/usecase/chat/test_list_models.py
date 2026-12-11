"""Tests for ListModelsUseCase."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.litellm_catalog_cache_repository import (
    LiteLLMCatalogCacheRecord,
    LiteLLMCatalogCacheRepositoryInterface,
)
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.domain.value_objects.identifiers import ProviderModelId, TokenCount
from filomesa.domain.value_objects.model_metadata import (
    ContextWindowSource,
    InputLimitSource,
    LiteLLMCapabilitySignals,
)
from filomesa.domain.value_objects.model_selector_settings import (
    ContextWindowOverride,
    ModelSelectorSettings,
)
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.usecase.chat.list_models import (
    ListModelsUseCase,
    ListModelsUseCaseRequest,
    ListModelsUseCaseResponse,
)
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_list_models_with_provider_registry import StubProvider

USER_ID = uuid.uuid4()


class StubLiteLLMContextCatalog:
    """Stub LiteLLM catalog lookup returning fixed bare-key token and capability maps."""

    def __init__(
        self,
        catalog: dict[str, TokenCount] | None = None,
        *,
        capabilities: dict[str, LiteLLMCapabilitySignals] | None = None,
        persistence_candidate: LiteLLMCatalogCacheRecord | None = None,
    ) -> None:
        self._catalog = catalog or {}
        self._capabilities = capabilities or {}
        self.lookups: list[ProviderModelId] = []
        self.capability_lookups: list[ProviderModelId] = []
        self._persistence_candidate = persistence_candidate
        self.saved: LiteLLMCatalogCacheRecord | None = None

    async def get_max_input_tokens(self, provider_local_id: ProviderModelId) -> TokenCount | None:
        self.lookups.append(provider_local_id)
        return self._catalog.get(provider_local_id)

    async def get_capabilities(self, provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals | None:
        self.capability_lookups.append(provider_local_id)
        return self._capabilities.get(provider_local_id)

    def restore_persisted_cache(self, record: LiteLLMCatalogCacheRecord | None) -> None:
        del record

    def get_persistence_candidate(self) -> LiteLLMCatalogCacheRecord | None:
        return self._persistence_candidate

    def mark_persistence_saved(self, record: LiteLLMCatalogCacheRecord) -> None:
        self.saved = record

    def set_fetch_url(self, fetch_url: str) -> None:
        del fetch_url

    def set_ttl_seconds(self, ttl_seconds: int) -> None:
        del ttl_seconds


_NO_CONTEXT_LENGTH = object()


_NO_ARCHITECTURE = object()
_NO_CAPABILITIES = object()


def _make_model(
    model_id: str,
    owned_by: str = "openai",
    created: int = 1677610602,
    name: str | None = None,
    context_length: object = _NO_CONTEXT_LENGTH,
    architecture: object = _NO_ARCHITECTURE,
    capabilities: object = _NO_CAPABILITIES,
    meta: object = _NO_CONTEXT_LENGTH,
) -> Model:
    model = Model(id=model_id, created=created, object="model", owned_by=owned_by)
    update: dict[str, object] = {}
    if name is not None:
        update["name"] = name
    if context_length is not _NO_CONTEXT_LENGTH:
        update["context_length"] = context_length
    if architecture is not _NO_ARCHITECTURE:
        update["architecture"] = architecture
    if capabilities is not _NO_CAPABILITIES:
        update["capabilities"] = capabilities
    if meta is not _NO_CONTEXT_LENGTH:
        update["meta"] = meta
    if not update:
        return model
    return model.model_copy(update=update)


def _make_use_case(
    chat_domain_service: ChatDomainService,
    providers: dict[str, StubProvider] | None = None,
    uow: StubUnitOfWork | None = None,
    litellm_catalog: LiteLLMContextCatalogLookup | None = None,
) -> ListModelsUseCase:
    registry = make_provider_registry()
    for provider_id, provider in (providers or {}).items():
        registry.register(provider_id, provider)
    return ListModelsUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        unit_of_work=uow or StubUnitOfWork(),
        litellm_catalog=litellm_catalog,
    )


def _request() -> ListModelsUseCaseRequest:
    return ListModelsUseCaseRequest(user_id=USER_ID)


class TestListModelsUseCase:
    """Test cases for ListModelsUseCase."""

    @pytest.fixture
    def sample_models(self) -> list[Model]:
        """Sample models list."""
        return [
            _make_model("gpt-3.5-turbo"),
            _make_model("gpt-4", created=1687882411),
        ]

    @pytest.mark.asyncio
    async def test_list_models_success(
        self,
        chat_domain_service: ChatDomainService,
        sample_models: list[Model],
    ) -> None:
        """Test successful models listing via provider registry."""
        provider = StubProvider(models=sample_models)
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        assert isinstance(result, ListModelsUseCaseResponse)
        assert len(result.models) == 2
        assert result.models[0].id == "openai/gpt-3.5-turbo"
        assert result.models[1].id == "openai/gpt-4"
        assert result.models[0].model_dump()["provider_id"] == "openai"
        assert result.models[1].model_dump()["provider_id"] == "openai"

    @pytest.mark.asyncio
    async def test_list_models_empty_result(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Test models listing with empty result."""
        provider = StubProvider(models=[])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        assert isinstance(result, ListModelsUseCaseResponse)
        assert len(result.models) == 0

    @pytest.mark.asyncio
    async def test_list_models_service_error_propagation(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Test that provider errors are collected as partial_errors."""
        service_error = AppException(ServerErrorCode.INTERNAL_ERROR, "Failed to list models")
        provider = StubProvider(error=service_error)
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        assert result.partial_errors is not None
        assert any("openai" in e for e in result.partial_errors)

    @pytest.mark.asyncio
    async def test_list_models_request_validation(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Test UseCase request validation."""
        valid_request = _request()
        assert isinstance(valid_request, ListModelsUseCaseRequest)

    @pytest.mark.asyncio
    async def test_list_models_single_model(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Test listing with single model."""
        single_model = [_make_model("text-davinci-003", owned_by="openai-internal", created=1669599635)]
        provider = StubProvider(models=single_model)
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        assert len(result.models) == 1
        assert result.models[0].id == "openai/text-davinci-003"
        assert result.models[0].owned_by == "openai-internal"

    @pytest.mark.asyncio
    async def test_list_models_preserves_nested_provider_local_id(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """A slash in a local model ID is not parsed as another provider."""
        provider = StubProvider(models=[_make_model("owner/model:tag")])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        assert result.models[0].id == "openai/owner/model:tag"

    @pytest.mark.asyncio
    async def test_list_models_resolves_family_and_size_from_llama_swap_metadata(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider_model_id = "primary/gemma-4-31b/jang_4m-crack:Q4_K_M--64k-q4-off"
        provider = StubProvider(
            models=[
                _make_model(
                    provider_model_id,
                    name="display-name without attributes",
                    meta={"llamaswap": {"model_family": "gemma-4-31b", "estimated_vram_bytes": 30_494_267_802}},
                )
            ]
        )
        use_case = _make_use_case(chat_domain_service, {"local": provider})

        result = await use_case.execute(_request())

        assert result.models[0].id == f"local/{provider_model_id}"
        qualified_model = result.models[0]
        qualified_model_data = qualified_model.model_dump()
        assert qualified_model_data["provider_id"] == "local"
        assert qualified_model_data["model_family"] == "gemma-4-31b"
        assert qualified_model_data["estimated_vram_bytes"] == 30_494_267_802

    @pytest.mark.asyncio
    async def test_list_models_keeps_model_when_size_is_non_finite(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(
            models=[_make_model("oversized", meta={"llamaswap": {"estimated_vram_bytes": float("inf")}})]
        )
        use_case = _make_use_case(chat_domain_service, {"local": provider})

        result = await use_case.execute(_request())

        assert result.partial_errors is None
        assert len(result.models) == 1
        assert result.models[0].model_dump()["estimated_vram_bytes"] is None

    @pytest.mark.asyncio
    async def test_list_models_resolves_context_window_from_provider_reported_context_length(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4", context_length=32000)])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["context_window_tokens"] == 32000
        assert data["context_window_source"] == ContextWindowSource.PROVIDER_REPORTED

    @pytest.mark.asyncio
    async def test_list_models_normalizes_bool_context_length_to_unknown(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """bool is an int subclass in Python; True/False must not be misread as 1/0 tokens."""
        provider = StubProvider(models=[_make_model("gpt-4", context_length=True)])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["context_window_tokens"] is None
        assert data["context_window_source"] is None

    @pytest.mark.asyncio
    async def test_list_models_normalizes_negative_context_length_to_unknown(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4", context_length=-1)])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["context_window_tokens"] is None
        assert data["context_window_source"] is None

    @pytest.mark.asyncio
    async def test_list_models_configured_override_takes_precedence_over_provider_reported(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        uow = StubUnitOfWork()
        uow._system_config._config = SystemConfig(
            model_selector=ModelSelectorSettings(
                context_window_overrides=[ContextWindowOverride(model_id="openai/gpt-4", context_window_tokens=8000)],
            ),
        )
        provider = StubProvider(models=[_make_model("gpt-4", context_length=32000)])
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, uow=uow)

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["context_window_tokens"] == 8000
        assert data["context_window_source"] == ContextWindowSource.CONFIGURED

    @pytest.mark.asyncio
    async def test_list_models_leaves_context_window_unknown_without_provider_value_or_override(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4")])
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["context_window_tokens"] is None
        assert data["context_window_source"] is None


class TestResolveInputLimitFromLiteLLMCatalog:
    """Literal expected-value table for input-limit source resolution against the LiteLLM catalog."""

    @pytest.mark.asyncio
    async def test_no_litellm_catalog_wired_leaves_input_limit_unknown(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Fail-first regression: without a wired catalog, input limit stays unknown."""
        provider = StubProvider(models=[_make_model("gpt-4")], supports_litellm_catalog=True)
        use_case = _make_use_case(chat_domain_service, {"openai": provider})

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["input_limit_tokens"] is None
        assert data["input_limit_source"] is None

    @pytest.mark.asyncio
    async def test_eligible_provider_bare_key_match_resolves_litellm_catalog_source(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4")], supports_litellm_catalog=True)
        catalog = StubLiteLLMContextCatalog({"gpt-4": 128000})
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["input_limit_tokens"] == 128000
        assert data["input_limit_source"] == InputLimitSource.LITELLM_CATALOG
        assert catalog.lookups == ["gpt-4"]

    @pytest.mark.asyncio
    async def test_ineligible_provider_never_calls_catalog_even_on_bare_key_match(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """Provider eligibility is decided by the factory/ProviderType, not string matching."""
        provider = StubProvider(models=[_make_model("gpt-4")], supports_litellm_catalog=False)
        catalog = StubLiteLLMContextCatalog({"gpt-4": 128000})
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["input_limit_tokens"] is None
        assert data["input_limit_source"] is None
        assert catalog.lookups == []

    @pytest.mark.asyncio
    async def test_no_catalog_match_leaves_input_limit_unknown(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("unknown-model")], supports_litellm_catalog=True)
        catalog = StubLiteLLMContextCatalog({"gpt-4": 128000})
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["input_limit_tokens"] is None
        assert data["input_limit_source"] is None

    @pytest.mark.asyncio
    async def test_context_window_tokens_takes_precedence_and_skips_litellm_lookup(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        """A resolved context window must not be overwritten by the LiteLLM input limit."""
        provider = StubProvider(models=[_make_model("gpt-4", context_length=32000)], supports_litellm_catalog=True)
        catalog = StubLiteLLMContextCatalog({"gpt-4": 128000})
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        data = result.models[0].model_dump()
        assert data["context_window_tokens"] == 32000
        assert data["context_window_source"] == ContextWindowSource.PROVIDER_REPORTED
        assert data["input_limit_tokens"] is None
        assert data["input_limit_source"] is None
        assert catalog.lookups == []


class TestPersistLiteLLMCatalogCache:
    """The auxiliary cache-persistence step must never fail model listing."""

    @pytest.mark.asyncio
    async def test_pending_candidate_is_persisted_and_marked_saved(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4")])
        candidate = LiteLLMCatalogCacheRecord(catalog={"gpt-4": 128000}, fetched_at=datetime.now(UTC))
        catalog = StubLiteLLMContextCatalog(persistence_candidate=candidate)
        uow = StubUnitOfWork()
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, uow=uow, litellm_catalog=catalog)

        await use_case.execute(_request())

        assert await uow.litellm_catalog_cache.get() == candidate
        assert catalog.saved == candidate

    @pytest.mark.asyncio
    async def test_persistence_failure_is_logged_and_does_not_fail_model_listing(
        self,
        chat_domain_service: ChatDomainService,
    ) -> None:
        provider = StubProvider(models=[_make_model("gpt-4")])
        candidate = LiteLLMCatalogCacheRecord(catalog={"gpt-4": 128000}, fetched_at=datetime.now(UTC))
        catalog = StubLiteLLMContextCatalog(persistence_candidate=candidate)
        uow = StubUnitOfWork()
        failing_repository = AsyncMock(spec=LiteLLMCatalogCacheRepositoryInterface)
        failing_repository.upsert.side_effect = RuntimeError("db unavailable")
        uow._litellm_catalog_cache = failing_repository
        use_case = _make_use_case(chat_domain_service, {"openai": provider}, uow=uow, litellm_catalog=catalog)

        result = await use_case.execute(_request())

        assert len(result.models) == 1
        assert catalog.saved is None

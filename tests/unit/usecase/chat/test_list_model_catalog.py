"""Tests for ListModelCatalogUseCase."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.litellm_catalog_cache_repository import (
    LiteLLMCatalogCacheRecord,
    LiteLLMCatalogCacheRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import ProviderModelId, TokenCount
from filomesa.domain.value_objects.model_identity import build_model_annotation_key
from filomesa.domain.value_objects.model_metadata import (
    CapabilitySupport,
    LiteLLMCapabilitySignals,
    ModelCapabilities,
)
from filomesa.domain.value_objects.model_setting import ModelLabelDefinition, ModelSetting
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.chat.list_model_catalog import ListModelCatalogUseCase, ListModelCatalogUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_list_model_catalog_support import StubProvider


class StubLiteLLMContextCatalog:
    def __init__(
        self,
        capabilities: dict[str, LiteLLMCapabilitySignals],
        *,
        max_input_tokens: dict[str, TokenCount] | None = None,
        persistence_candidate: LiteLLMCatalogCacheRecord | None = None,
    ) -> None:
        self._capabilities = capabilities
        self._max_input_tokens = max_input_tokens or {}
        self._persistence_candidate = persistence_candidate
        self.saved: LiteLLMCatalogCacheRecord | None = None

    async def get_max_input_tokens(self, provider_local_id: ProviderModelId) -> TokenCount | None:
        return self._max_input_tokens.get(provider_local_id)

    async def get_capabilities(self, provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals | None:
        return self._capabilities.get(provider_local_id)

    def restore_persisted_cache(self, record: object) -> None:
        del record

    def get_persistence_candidate(self) -> LiteLLMCatalogCacheRecord | None:
        return self._persistence_candidate

    def mark_persistence_saved(self, record: LiteLLMCatalogCacheRecord) -> None:
        self.saved = record

    def set_fetch_url(self, fetch_url: str) -> None:
        del fetch_url

    def set_ttl_seconds(self, ttl_seconds: int) -> None:
        del ttl_seconds


def _model(model_id: str, name: str | None = None, meta: dict[str, object] | None = None) -> Model:
    model = Model(id=model_id, created=123456, object="model", owned_by="test")
    if name is None and meta is None:
        return model
    update: dict[str, object] = {}
    if name is not None:
        update["name"] = name
    if meta is not None:
        update["meta"] = meta
    return model.model_copy(update=update)


@pytest.mark.asyncio
async def test_catalog_merges_provider_appearances_annotations_and_labels() -> None:
    user_id = uuid.uuid4()
    model = _model("gpt-4o").model_copy(update={"context_length": 32768})
    label_id = "ml_fast01"
    canonical_key = build_model_annotation_key("openai/gpt-4o")
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            canonical_key: ModelSetting(alias="Daily model", notes="fast enough", label_ids=[label_id], favorite=True)
        },
        model_label_definitions={
            label_id: ModelLabelDefinition(label_id=label_id, name="Fast"),
        },
    )
    registry = make_provider_registry()
    registry.register(
        "openai",
        StubProvider(models=[model], supports_model_management=True),
        name="OpenAI",
        provider_type=ProviderType.OPENAI_COMPATIBLE,
    )

    result = await ListModelCatalogUseCase(uow, registry).execute(ListModelCatalogUseCaseRequest(user_id=user_id))

    catalog = result.catalog
    assert catalog.partial_errors == []
    assert len(catalog.items) == 1
    item = catalog.items[0]
    assert item.canonical_model_key == canonical_key
    assert item.display_name == "Daily model"
    assert item.available is True
    assert item.annotation is not None
    assert item.annotation.notes == "fast enough"
    assert item.provider_appearances[0].provider_id == "openai"
    assert item.provider_appearances[0].provider_name == "OpenAI"
    assert item.provider_appearances[0].provider_type is ProviderType.OPENAI_COMPATIBLE
    assert item.provider_appearances[0].provider_local_id == "gpt-4o"
    assert item.provider_appearances[0].wire_model_id == "openai/gpt-4o"
    assert item.provider_appearances[0].supports_management is True
    assert item.context_window_tokens == 32768
    assert catalog.label_definitions[0].label_id == label_id
    assert catalog.label_usage_counts[0].label_id == label_id
    assert catalog.label_usage_counts[0].count == 1


@pytest.mark.asyncio
async def test_catalog_keeps_unavailable_annotated_models_with_partial_provider_errors() -> None:
    user_id = uuid.uuid4()
    orphan_key = "mk1:orphan-model:aaaaaaaaaaaa"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={orphan_key: ModelSetting(alias="Old local model", notes="keep this")},
    )
    registry = make_provider_registry()
    registry.register("openai", StubProvider(models=[_model("gpt-4o")]))
    registry.register(
        "broken",
        StubProvider(error=AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive")),
    )

    result = await ListModelCatalogUseCase(uow, registry).execute(ListModelCatalogUseCaseRequest(user_id=user_id))

    catalog = result.catalog
    assert {item.canonical_model_key for item in catalog.items} == {
        build_model_annotation_key("openai/gpt-4o"),
        orphan_key,
    }
    orphan = next(item for item in catalog.items if item.canonical_model_key == orphan_key)
    assert orphan.available is False
    assert orphan.display_name == "Old local model"
    assert orphan.provider_appearances == []
    assert orphan.model_match_key == "mm1:orphan-model"
    assert catalog.partial_errors[0].provider_id == "broken"
    assert catalog.partial_errors[0].message == "Provider is inactive"


@pytest.mark.asyncio
async def test_catalog_reports_merge_candidates_without_sharing_annotations() -> None:
    user_id = uuid.uuid4()
    first_key = build_model_annotation_key("p1/a:b")
    second_key = build_model_annotation_key("p2/a/b")
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={first_key: ModelSetting(notes="first only")},
    )
    registry = make_provider_registry()
    registry.register("p1", StubProvider(models=[_model("a:b")]))
    registry.register("p2", StubProvider(models=[_model("a/b")]))

    result = await ListModelCatalogUseCase(uow, registry).execute(ListModelCatalogUseCaseRequest(user_id=user_id))

    by_key = {item.canonical_model_key: item for item in result.catalog.items}
    assert by_key[first_key].model_match_key == by_key[second_key].model_match_key
    assert by_key[first_key].annotation is not None
    assert by_key[second_key].annotation is None
    assert len(result.catalog.annotation_merge_candidates) == 1
    merge_candidate = result.catalog.annotation_merge_candidates[0]
    assert merge_candidate.source_canonical_model_key == first_key
    assert merge_candidate.target_canonical_model_key == second_key
    assert merge_candidate.source_model_match_key == by_key[first_key].model_match_key
    assert merge_candidate.target_model_match_key == by_key[second_key].model_match_key
    assert merge_candidate.confidence == "high"


@pytest.mark.asyncio
async def test_catalog_reports_annotated_duplicate_collision_as_merge_candidate() -> None:
    user_id = uuid.uuid4()
    first_key = build_model_annotation_key("p1/a:b")
    second_key = build_model_annotation_key("p2/a/b")
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            first_key: ModelSetting(notes="first"),
            second_key: ModelSetting(notes="second"),
        },
    )
    registry = make_provider_registry()
    registry.register("p1", StubProvider(models=[_model("a:b")]))
    registry.register("p2", StubProvider(models=[_model("a/b")]))

    result = await ListModelCatalogUseCase(uow, registry).execute(ListModelCatalogUseCaseRequest(user_id=user_id))

    candidates = result.catalog.annotation_merge_candidates
    assert len(candidates) == 1
    assert {candidates[0].source_canonical_model_key, candidates[0].target_canonical_model_key} == {
        first_key,
        second_key,
    }
    assert candidates[0].reason == "same_match_key"


@pytest.mark.asyncio
async def test_catalog_uses_explicit_llama_swap_family_metadata() -> None:
    user_id = uuid.uuid4()
    registry = make_provider_registry()
    registry.register(
        "local",
        StubProvider(models=[_model("opaque-model", meta={"llamaswap": {"model_family": "gemma"}})]),
    )

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    appearance = result.catalog.items[0].provider_appearances[0]
    assert appearance.model_family == "gemma"


@pytest.mark.asyncio
async def test_catalog_resolves_family_and_size_from_llama_swap_metadata() -> None:
    user_id = uuid.uuid4()
    provider_local_id = "primary/gemma-4-31b/jang_4m-crack:Q4_K_M--64k-q4-off"
    registry = make_provider_registry()
    registry.register(
        "local",
        StubProvider(
            models=[
                _model(
                    provider_local_id,
                    name="display-name without attributes",
                    meta={"llamaswap": {"model_family": "gemma-4-31b", "estimated_vram_bytes": 30_494_267_802}},
                )
            ]
        ),
    )

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    item = result.catalog.items[0]
    appearance = item.provider_appearances[0]
    assert appearance.provider_local_id == provider_local_id
    assert appearance.model_family == "gemma-4-31b"
    assert appearance.estimated_vram_bytes == 30_494_267_802
    assert item.model_family == "gemma-4-31b"
    assert item.estimated_vram_bytes == 30_494_267_802


@pytest.mark.asyncio
async def test_catalog_keeps_model_when_size_is_non_finite() -> None:
    user_id = uuid.uuid4()
    registry = make_provider_registry()
    registry.register(
        "local",
        StubProvider(models=[_model("oversized", meta={"llamaswap": {"estimated_vram_bytes": float("inf")}})]),
    )

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    item = result.catalog.items[0]
    assert item.estimated_vram_bytes is None
    assert item.provider_appearances[0].estimated_vram_bytes is None


@pytest.mark.asyncio
async def test_catalog_resolves_size_and_aggregates_first_non_null_attributes() -> None:
    user_id = uuid.uuid4()
    provider_local_id = "opaque-model"
    null_attribute_model = _model(provider_local_id)
    middle_attribute_model = _model(
        provider_local_id,
        meta={"llamaswap": {"model_family": "middle-family", "estimated_vram_bytes": 30_064_771_072}},
    )
    last_attribute_model = _model(
        provider_local_id,
        meta={"llamaswap": {"model_family": "last-family", "estimated_vram_bytes": 14_495_514_624}},
    )
    registry = make_provider_registry()
    registry.register("z-provider", StubProvider(models=[last_attribute_model]))
    registry.register("m-provider", StubProvider(models=[middle_attribute_model]))
    registry.register("a-provider", StubProvider(models=[null_attribute_model]))

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    item = next(item for item in result.catalog.items if item.model_match_key == "mm1:opaque-model")
    assert [appearance.wire_model_id for appearance in item.provider_appearances] == [
        "a-provider/opaque-model",
        "m-provider/opaque-model",
        "z-provider/opaque-model",
    ]
    assert item.provider_appearances[0].model_family is None
    assert item.provider_appearances[0].estimated_vram_bytes is None
    assert item.provider_appearances[1].model_family == "middle-family"
    assert item.provider_appearances[1].estimated_vram_bytes == 30_064_771_072
    assert item.model_family == "middle-family"
    assert item.estimated_vram_bytes == 30_064_771_072


@pytest.mark.asyncio
async def test_catalog_uses_capabilities_attached_to_provider_model() -> None:
    user_id = uuid.uuid4()
    model = _model("vision-model").model_copy(
        update={
            "architecture": {"input_modalities": ["text", "image"]},
            "capabilities": ModelCapabilities(image_input=CapabilitySupport.SUPPORTED),
        }
    )
    registry = make_provider_registry()
    registry.register("local", StubProvider(models=[model]))

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    assert result.catalog.items[0].capabilities.image_input == CapabilitySupport.SUPPORTED
    assert result.catalog.items[0].provider_appearances[0].capabilities.image_input == CapabilitySupport.SUPPORTED


@pytest.mark.asyncio
async def test_catalog_resolves_capabilities_from_raw_provider_declaration() -> None:
    """When no pre-resolved `ModelCapabilities` is attached, raw architecture/capabilities extensions are resolved."""
    user_id = uuid.uuid4()
    model = _model("vision-model").model_copy(update={"architecture": {"input_modalities": ["text", "image"]}})
    registry = make_provider_registry()
    registry.register("local", StubProvider(models=[model]))

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    assert result.catalog.items[0].capabilities.image_input == CapabilitySupport.SUPPORTED
    assert result.catalog.items[0].provider_appearances[0].capabilities.image_input == CapabilitySupport.SUPPORTED


@pytest.mark.asyncio
async def test_catalog_uses_litellm_capability_fallback_for_eligible_provider() -> None:
    user_id = uuid.uuid4()
    registry = make_provider_registry()
    registry.register(
        "openai-compatible",
        StubProvider(
            models=[_model("catalog-only")],
            supports_litellm_catalog=True,
        ),
    )
    catalog = StubLiteLLMContextCatalog(
        {
            "catalog-only": LiteLLMCapabilitySignals(
                supports_vision=True,
                supports_audio_input=False,
                supports_audio_output=True,
            )
        },
        max_input_tokens={"catalog-only": 8192},
    )

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry, catalog).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    capabilities = result.catalog.items[0].capabilities
    assert capabilities == ModelCapabilities(
        image_input=CapabilitySupport.SUPPORTED,
        image_output=CapabilitySupport.UNKNOWN,
        audio_input=CapabilitySupport.UNSUPPORTED,
        audio_output=CapabilitySupport.SUPPORTED,
    )
    assert result.catalog.items[0].provider_appearances[0].capabilities == capabilities
    assert result.catalog.items[0].input_limit_tokens == 8192


@pytest.mark.asyncio
async def test_catalog_display_name_falls_back_to_annotation_key_stem_for_unavailable_model() -> None:
    user_id = uuid.uuid4()
    orphan_key = "mk1:orphan-model:aaaaaaaaaaaa"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={orphan_key: ModelSetting()},
    )

    result = await ListModelCatalogUseCase(uow, make_provider_registry()).execute(
        ListModelCatalogUseCaseRequest(user_id=user_id)
    )

    assert result.catalog.items[0].display_name == "orphan-model"


@pytest.mark.asyncio
async def test_catalog_persists_pending_litellm_cache_and_marks_it_saved() -> None:
    candidate = LiteLLMCatalogCacheRecord(catalog={"gpt-4o": 128000}, fetched_at=datetime.now(UTC))
    catalog = StubLiteLLMContextCatalog({}, persistence_candidate=candidate)
    uow = StubUnitOfWork()
    registry = make_provider_registry()
    registry.register("local", StubProvider(models=[_model("gpt-4o")]))

    await ListModelCatalogUseCase(uow, registry, catalog).execute(ListModelCatalogUseCaseRequest(user_id=uuid.uuid4()))

    assert await uow.litellm_catalog_cache.get() == candidate
    assert catalog.saved == candidate


@pytest.mark.asyncio
async def test_catalog_cache_persistence_failure_does_not_fail_listing() -> None:
    candidate = LiteLLMCatalogCacheRecord(catalog={"gpt-4o": 128000}, fetched_at=datetime.now(UTC))
    catalog = StubLiteLLMContextCatalog({}, persistence_candidate=candidate)
    uow = StubUnitOfWork()
    failing_repository = AsyncMock(spec=LiteLLMCatalogCacheRepositoryInterface)
    failing_repository.upsert.side_effect = RuntimeError("db unavailable")
    uow._litellm_catalog_cache = failing_repository
    registry = make_provider_registry()
    registry.register("local", StubProvider(models=[_model("gpt-4o")]))

    result = await ListModelCatalogUseCase(uow, registry, catalog).execute(
        ListModelCatalogUseCaseRequest(user_id=uuid.uuid4())
    )

    assert len(result.catalog.items) == 1
    assert catalog.saved is None

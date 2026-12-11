"""Use case for building the management model catalog."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.domain.services.llm_provider import (
    LLMProviderInterface,
    supports_litellm_catalog,
    supports_model_management,
)
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import (
    ModelAnnotationKey,
    ModelMatchKey,
    ProviderId,
    UserId,
)
from filomesa.domain.value_objects.model_catalog import (
    ModelCatalog,
    ModelCatalogItem,
    ModelCatalogPartialError,
    ModelLabelUsageCount,
    ProviderAppearance,
)
from filomesa.domain.value_objects.model_metadata import resolve_model_capabilities
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinition,
    ModelLabelGroupDefinition,
    ModelSetting,
)
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.chat.list_model_catalog_appearance import build_provider_appearance
from filomesa.usecase.chat.model_annotation_copy_candidates import build_annotation_merge_candidates
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class ListModelCatalogUseCaseRequest(UseCaseRequest):
    """Request for the model management catalog."""

    user_id: UserId


class ListModelCatalogUseCaseResponse(UseCaseResponse):
    """Response for the model management catalog."""

    catalog: ModelCatalog


class ListModelCatalogUseCase(BaseUseCase[ListModelCatalogUseCaseRequest, ListModelCatalogUseCaseResponse]):
    """Build an annotated model catalog from provider availability and user settings."""

    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        provider_registry: ProviderRegistryInterface,
        litellm_catalog: LiteLLMContextCatalogLookup | None = None,
    ):
        """Initialize with required services.

        `litellm_catalog` is optional so tests and callers that do not care
        about the LiteLLM fallback can omit it; when absent, capabilities
        resolve from provider-direct signals only.
        """
        self._uow = unit_of_work
        self._provider_registry = provider_registry
        self._litellm_catalog = litellm_catalog
        self._logger = logging.getLogger(__name__)

    async def execute(self, request: ListModelCatalogUseCaseRequest) -> ListModelCatalogUseCaseResponse:
        setting, model_selector_settings = await self._load_inputs(request.user_id)
        appearances, partial_errors = await self._list_provider_appearances(model_selector_settings)
        await self._persist_litellm_catalog_cache()
        catalog = _build_catalog(setting, appearances, partial_errors)
        return ListModelCatalogUseCaseResponse(catalog=catalog)

    async def _load_inputs(self, user_id: UserId) -> tuple[UserSetting, ModelSelectorSettings]:
        async with self._uow:
            read_result = await self._uow.user_setting_query.get_by_user_id(user_id)
            setting = read_result.setting if read_result is not None else UserSetting(user_id=user_id)
            config = await self._uow.system_config.get()
            if self._litellm_catalog is not None:
                persisted_catalog = await self._uow.litellm_catalog_cache.get()
                self._litellm_catalog.restore_persisted_cache(persisted_catalog)
            await self._uow.commit()
            return setting, config.model_selector if config is not None else SystemConfig().model_selector

    async def _persist_litellm_catalog_cache(self) -> None:
        if self._litellm_catalog is None:
            return
        candidate = self._litellm_catalog.get_persistence_candidate()
        if candidate is None:
            return
        try:
            async with self._uow:
                await self._uow.litellm_catalog_cache.upsert(candidate)
                await self._uow.commit()
            self._litellm_catalog.mark_persistence_saved(candidate)
        except Exception as exc:  # noqa: BLE001 - auxiliary persistence must not fail catalog listing
            self._logger.warning("Failed to persist LiteLLM catalog cache: %s", exc)

    async def _list_provider_appearances(
        self,
        model_selector_settings: ModelSelectorSettings,
    ) -> tuple[list[tuple[ModelAnnotationKey, ProviderAppearance]], list[ModelCatalogPartialError]]:
        appearances: list[tuple[ModelAnnotationKey, ProviderAppearance]] = []
        errors: list[ModelCatalogPartialError] = []
        registered_providers = self._provider_registry.list_provider_ids()
        results = await asyncio.gather(
            *(self._list_one_provider(provider_id, model_selector_settings) for provider_id in registered_providers)
        )
        for provider_appearances, partial_error in results:
            appearances.extend(provider_appearances)
            if partial_error is not None:
                errors.append(partial_error)

        return appearances, errors

    async def _list_one_provider(
        self,
        provider_id: ProviderId,
        model_selector_settings: ModelSelectorSettings,
    ) -> tuple[list[tuple[ModelAnnotationKey, ProviderAppearance]], ModelCatalogPartialError | None]:
        try:
            provider = self._provider_registry.get(provider_id)
            appearances = await self._get_provider_appearances(provider_id, provider, model_selector_settings)
            return appearances, None
        except AppException as exc:
            return [], ModelCatalogPartialError(
                provider_id=provider_id,
                message=exc.message or exc.error_code.value,
            )

    async def _get_provider_appearances(
        self,
        provider_id: ProviderId,
        provider: LLMProviderInterface,
        model_selector_settings: ModelSelectorSettings,
    ) -> list[tuple[ModelAnnotationKey, ProviderAppearance]]:
        provider_name = self._provider_registry.get_provider_name(provider_id)
        provider_type = self._provider_registry.get_provider_type(provider_id)
        supports_management = supports_model_management(provider)
        catalog_eligible = supports_litellm_catalog(provider)
        models = await provider.get_available_models()
        return [
            await build_provider_appearance(
                provider_id=provider_id,
                provider_name=provider_name,
                provider_type=provider_type,
                supports_management=supports_management,
                catalog_eligible=catalog_eligible,
                litellm_catalog=self._litellm_catalog,
                model_selector_settings=model_selector_settings,
                model=model,
            )
            for model in models
        ]


def _build_catalog(
    setting: UserSetting,
    appearances: list[tuple[ModelAnnotationKey, ProviderAppearance]],
    partial_errors: list[ModelCatalogPartialError],
) -> ModelCatalog:
    annotations = setting.model_preferences or {}
    definitions = setting.model_label_definitions or {}
    group_definitions = setting.model_label_group_definitions or {}
    appearances_by_key: dict[ModelAnnotationKey, list[ProviderAppearance]] = {}
    match_keys: dict[ModelAnnotationKey, ModelMatchKey] = {}

    for canonical_model_key, appearance in appearances:
        appearances_by_key.setdefault(canonical_model_key, []).append(appearance)
        match_keys[canonical_model_key] = appearance.model_match_key

    for canonical_model_key in annotations:
        match_keys.setdefault(canonical_model_key, _match_key_from_annotation_key(canonical_model_key))

    items = [
        _build_catalog_item(
            canonical_model_key=canonical_model_key,
            annotation=annotations.get(canonical_model_key),
            appearances=appearances_by_key.get(canonical_model_key, []),
            model_match_key=match_keys[canonical_model_key],
        )
        for canonical_model_key in sorted(match_keys, key=lambda key: _sort_key(key, annotations, appearances_by_key))
    ]

    return ModelCatalog(
        items=items,
        label_definitions=_sort_label_definitions(definitions),
        label_group_definitions=_sort_label_group_definitions(group_definitions),
        label_usage_counts=_build_label_usage_counts(annotations, definitions),
        partial_errors=partial_errors,
        annotation_merge_candidates=build_annotation_merge_candidates(items),
    )


def _build_catalog_item(
    *,
    canonical_model_key: ModelAnnotationKey,
    annotation: ModelSetting | None,
    appearances: list[ProviderAppearance],
    model_match_key: ModelMatchKey,
) -> ModelCatalogItem:
    sorted_appearances = sorted(appearances, key=lambda appearance: appearance.wire_model_id)
    first_appearance = sorted_appearances[0] if sorted_appearances else None
    display_name = _display_name(canonical_model_key, annotation, first_appearance)
    return ModelCatalogItem(
        canonical_model_key=canonical_model_key,
        model_match_key=model_match_key,
        display_name=display_name,
        available=bool(appearances),
        provider_appearances=sorted_appearances,
        capabilities=first_appearance.capabilities if first_appearance else resolve_model_capabilities(),
        model_family=_first_non_null(appearance.model_family for appearance in sorted_appearances),
        estimated_vram_bytes=_first_non_null(appearance.estimated_vram_bytes for appearance in sorted_appearances),
        file_size_bytes=_first_non_null(appearance.file_size_bytes for appearance in sorted_appearances),
        context_window_tokens=_first_non_null(appearance.context_window_tokens for appearance in sorted_appearances),
        context_window_source=_first_non_null(appearance.context_window_source for appearance in sorted_appearances),
        input_limit_tokens=_first_non_null(appearance.input_limit_tokens for appearance in sorted_appearances),
        input_limit_source=_first_non_null(appearance.input_limit_source for appearance in sorted_appearances),
        annotation=annotation,
    )


def _first_non_null[T](values: Iterable[T | None]) -> T | None:
    for value in values:
        if value is not None:
            return value
    return None


def _display_name(
    canonical_model_key: ModelAnnotationKey,
    annotation: ModelSetting | None,
    appearance: ProviderAppearance | None,
) -> str:
    if annotation is not None and annotation.alias:
        return annotation.alias
    if appearance is not None:
        return appearance.provider_local_id
    return _annotation_key_stem(canonical_model_key)


def _build_label_usage_counts(
    annotations: dict[ModelAnnotationKey, ModelSetting],
    definitions: dict[str, ModelLabelDefinition],
) -> list[ModelLabelUsageCount]:
    counts = dict.fromkeys(definitions, 0)
    for annotation in annotations.values():
        for label_id in annotation.label_ids:
            counts[label_id] = counts.get(label_id, 0) + 1
    return [ModelLabelUsageCount(label_id=label_id, count=count) for label_id, count in sorted(counts.items())]


def _sort_label_definitions(definitions: dict[str, ModelLabelDefinition]) -> list[ModelLabelDefinition]:
    return sorted(
        definitions.values(), key=lambda label: (label.name.lower(), (label.icon or "").lower(), label.label_id)
    )


def _sort_label_group_definitions(
    definitions: dict[str, ModelLabelGroupDefinition],
) -> list[ModelLabelGroupDefinition]:
    return sorted(definitions.values(), key=lambda group: (group.name.lower(), group.group_id))


def _sort_key(
    canonical_model_key: ModelAnnotationKey,
    annotations: dict[ModelAnnotationKey, ModelSetting],
    appearances_by_key: dict[ModelAnnotationKey, list[ProviderAppearance]],
) -> tuple[int, str]:
    annotation = annotations.get(canonical_model_key)
    appearance = appearances_by_key.get(canonical_model_key, [None])[0]
    display_name = _display_name(canonical_model_key, annotation, appearance)
    return (0 if appearance is not None else 1, display_name.lower())


def _match_key_from_annotation_key(canonical_model_key: ModelAnnotationKey) -> ModelMatchKey:
    return f"mm1:{_annotation_key_stem(canonical_model_key)}"


def _annotation_key_stem(canonical_model_key: ModelAnnotationKey) -> str:
    return canonical_model_key.split(":", 2)[1]


__all__ = ["ListModelCatalogUseCase", "ListModelCatalogUseCaseRequest", "ListModelCatalogUseCaseResponse"]

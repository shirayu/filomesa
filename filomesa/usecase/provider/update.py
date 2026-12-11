from datetime import UTC, datetime

from pydantic import SecretStr, ValidationError

from filomesa.domain.entities.provider_config import RESERVED_PROVIDER_IDS, ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.errors.validation import validation_error_context
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.llm_provider_factory import LLMProviderFactory
from filomesa.domain.services.provider_config_domain_service import ProviderConfigDomainService
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds, ProviderId
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class UpdateProviderUseCaseRequest(UseCaseRequest):
    provider_id: ProviderId
    name: str | None = None
    provider_type: str | None = None
    base_url: str | None = None
    timeout_seconds: DurationSeconds | None = None
    model_management_url: str | None = None
    stream_first_token_timeout_seconds: DurationSeconds | None = None
    stream_inter_chunk_timeout_seconds: DurationSeconds | None = None
    stream_model_load_timeout_seconds: DurationSeconds | None = None
    is_active: bool | None = None
    api_key: SecretStr | None = None


class UpdateProviderUseCaseResponse(UseCaseResponse):
    provider: ProviderConfig


class UpdateProviderUseCase(BaseUseCase[UpdateProviderUseCaseRequest, UpdateProviderUseCaseResponse]):
    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        provider_registry: ProviderRegistryInterface,
        provider_factory: LLMProviderFactory,
        provider_model_list_cache: ProviderModelListCacheInterface | None = None,
    ) -> None:
        self._uow = unit_of_work
        self._registry = provider_registry
        self._provider_factory = provider_factory
        self._provider_model_list_cache = provider_model_list_cache

    @staticmethod
    def _apply_field_updates(
        data: dict[str, object],
        request: UpdateProviderUseCaseRequest,
    ) -> None:
        for field_name in (
            "name",
            "provider_type",
            "base_url",
            "timeout_seconds",
            "stream_first_token_timeout_seconds",
            "stream_inter_chunk_timeout_seconds",
            "stream_model_load_timeout_seconds",
            "is_active",
        ):
            if field_name not in request.model_fields_set:
                continue
            value = getattr(request, field_name)
            if value is not None:
                data[field_name] = value
        if "model_management_url" in request.model_fields_set:
            data["model_management_url"] = request.model_management_url

    @staticmethod
    def _extract_api_key(
        request: UpdateProviderUseCaseRequest,
    ) -> tuple[str | None, bool]:
        update_api_key = "api_key" in request.model_fields_set
        api_key_value = request.api_key.get_secret_value() if request.api_key else None
        return api_key_value, update_api_key

    @classmethod
    def _build_updated_config(
        cls,
        existing: ProviderConfig,
        request: UpdateProviderUseCaseRequest,
    ) -> ProviderConfig:
        if existing.id in RESERVED_PROVIDER_IDS:
            raise AppException(ProviderErrorCode.RESERVED_PROVIDER_ID, f"Provider ID '{existing.id}' is reserved")

        data = existing.model_dump()
        cls._apply_field_updates(data, request)
        data["updated_at"] = datetime.now(UTC)

        try:
            updated_config = ProviderConfig(**data)
        except ValidationError as exc:
            raise AppException(
                ValidationErrorCode.REQUEST_VALIDATION,
                str(exc),
                context=validation_error_context(exc),
            ) from exc

        return updated_config

    def _needs_provider_rebuild(self, request: UpdateProviderUseCaseRequest) -> bool:
        """Check if any fields that affect provider instance were changed."""
        rebuild_fields = {
            "provider_type",
            "base_url",
            "timeout_seconds",
            "model_management_url",
            "stream_first_token_timeout_seconds",
            "stream_inter_chunk_timeout_seconds",
            "stream_model_load_timeout_seconds",
            "api_key",
        }
        return bool(request.model_fields_set & rebuild_fields)

    async def _get_existing_config(
        self,
        provider_service: ProviderConfigDomainService,
        provider_id: ProviderId,
    ) -> ProviderConfig:
        existing = await provider_service.get_by_id(provider_id)
        if existing is None:
            raise AppException(ProviderErrorCode.PROVIDER_NOT_FOUND, "Provider not found")
        return existing

    @staticmethod
    def _select_updated_config(
        existing: ProviderConfig,
        request: UpdateProviderUseCaseRequest,
    ) -> ProviderConfig:
        update_fields = request.model_fields_set - {"api_key"}
        if not update_fields:
            if not request.model_fields_set:
                return existing
            return existing.model_copy(update={"updated_at": datetime.now(UTC)})
        return UpdateProviderUseCase._build_updated_config(existing, request)

    async def _resolve_api_key_for_rebuild(
        self,
        provider_service: ProviderConfigDomainService,
        request: UpdateProviderUseCaseRequest,
        *,
        needs_rebuild: bool,
    ) -> tuple[str | None, str | None, bool]:
        api_key_value, update_api_key = self._extract_api_key(request)
        if not needs_rebuild:
            return None, api_key_value, update_api_key
        if update_api_key:
            api_key_for_provider = api_key_value
        else:
            api_key_for_provider = await provider_service.get_api_key(request.provider_id)
        return api_key_for_provider, api_key_value, update_api_key

    def _sync_registry_after_commit(
        self,
        request: UpdateProviderUseCaseRequest,
        updated: ProviderConfig,
        *,
        needs_rebuild: bool,
        api_key_for_provider: str | None,
    ) -> None:
        if self._provider_model_list_cache is not None:
            self._provider_model_list_cache.invalidate(request.provider_id)
        if needs_rebuild:
            llm_provider = self._provider_factory(updated, api_key_for_provider)
        else:
            llm_provider = self._registry.get_any(updated.id)
        self._registry.update(
            updated.id,
            llm_provider,
            name=updated.name,
            provider_type=ProviderType(updated.provider_type),
            is_active=updated.is_active,
        )

    async def execute(self, request: UpdateProviderUseCaseRequest) -> UpdateProviderUseCaseResponse:
        api_key_for_provider: str | None = None
        needs_rebuild = self._needs_provider_rebuild(request)

        async with self._uow:
            provider_service = ProviderConfigDomainService(
                self._uow.provider_config_query,
                self._uow.provider_config_command,
            )
            existing = await self._get_existing_config(provider_service, request.provider_id)
            updated_config = self._select_updated_config(existing, request)
            api_key_for_provider, api_key_value, update_api_key = await self._resolve_api_key_for_rebuild(
                provider_service,
                request,
                needs_rebuild=needs_rebuild,
            )

            updated = await provider_service.update(
                updated_config,
                api_key_value,
                update_api_key=update_api_key,
            )

            if existing.is_active and updated.is_active is False:
                await self._uow.user_setting_command.clear_default_model_for_provider(request.provider_id)

            await self._uow.commit()

        # Sync to runtime registry after successful commit
        self._sync_registry_after_commit(
            request,
            updated,
            needs_rebuild=needs_rebuild,
            api_key_for_provider=api_key_for_provider,
        )

        return UpdateProviderUseCaseResponse(provider=updated)

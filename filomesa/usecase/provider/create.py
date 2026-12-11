from datetime import UTC, datetime

from pydantic import SecretStr, ValidationError

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.codes import ProviderErrorCode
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


class CreateProviderUseCaseRequest(UseCaseRequest):
    id: ProviderId
    name: str
    provider_type: str
    base_url: str
    timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_TIMEOUT
    model_management_url: str | None = None
    stream_first_token_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT
    stream_inter_chunk_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT
    stream_model_load_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_MODEL_LOAD_TIMEOUT
    is_active: bool = True
    api_key: SecretStr | None = None


class CreateProviderUseCaseResponse(UseCaseResponse):
    provider: ProviderConfig


class CreateProviderUseCase(BaseUseCase[CreateProviderUseCaseRequest, CreateProviderUseCaseResponse]):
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

    async def execute(self, request: CreateProviderUseCaseRequest) -> CreateProviderUseCaseResponse:
        async with self._uow:
            provider_service = ProviderConfigDomainService(
                self._uow.provider_config_query,
                self._uow.provider_config_command,
            )
            existing = await provider_service.get_by_id(request.id)
            if existing is not None:
                raise AppException(ProviderErrorCode.PROVIDER_ALREADY_EXISTS, "Provider already exists")

            now = datetime.now(UTC)
            try:
                config = ProviderConfig(
                    id=request.id,
                    name=request.name,
                    provider_type=request.provider_type,
                    base_url=request.base_url,
                    timeout_seconds=request.timeout_seconds,
                    model_management_url=request.model_management_url,
                    stream_first_token_timeout_seconds=request.stream_first_token_timeout_seconds,
                    stream_inter_chunk_timeout_seconds=request.stream_inter_chunk_timeout_seconds,
                    stream_model_load_timeout_seconds=request.stream_model_load_timeout_seconds,
                    is_active=request.is_active,
                    created_at=now,
                    updated_at=now,
                )
            except ValidationError as exc:
                raise AppException(
                    ProviderErrorCode.RESERVED_PROVIDER_ID,
                    str(exc),
                    context=validation_error_context(exc),
                ) from exc

            api_key_value = request.api_key.get_secret_value() if request.api_key else None
            created = await provider_service.create(config, api_key_value)

            await self._uow.commit()

        # Sync to runtime registry after successful commit
        api_key = request.api_key.get_secret_value() if request.api_key else None
        llm_provider = self._provider_factory(created, api_key)
        self._registry.register(
            created.id,
            llm_provider,
            name=created.name,
            provider_type=ProviderType(created.provider_type),
            is_active=created.is_active,
        )
        if self._provider_model_list_cache is not None:
            self._provider_model_list_cache.invalidate(created.id)

        return CreateProviderUseCaseResponse(provider=created)

from fastapi import Depends

from filomesa.domain.repositories.chat_session_query import ChatSessionQueryRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.chat_service import ChatDomainService, ChatServiceInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogLookup
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_model_list_cache import ProviderModelListCacheInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.infrastructure.config.models import Settings
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor
from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from filomesa.presentation.dependencies.browser_check_dependencies import get_optional_litellm_context_catalog_client
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_background_runtime_write_unit_of_work_factory,
    get_background_task_supervisor,
    get_chat_service,
    get_chat_session_query,
    get_chat_stream_registry,
    get_provider_registry,
    get_public_runtime_write_unit_of_work,
    get_runtime_resource_supervisor,
    get_settings,
    get_unit_of_work,
)
from filomesa.presentation.dependencies.media_dependencies import get_storage_service
from filomesa.presentation.dependencies.provider_model_list_dependencies import get_provider_model_list_cache
from filomesa.usecase.chat import (
    ChatCompletionUseCase,
    ContinueAssistantMessageUseCase,
    CopyModelAnnotationUseCase,
    ListModelCatalogUseCase,
    ListModelsUseCase,
    LoadModelUseCase,
    StreamRunningModelsUseCase,
    UnloadModelUseCase,
    UpdateChatSessionTitleUseCase,
)
from filomesa.usecase.chat.delete_chat_message import DeleteChatMessageUseCase
from filomesa.usecase.chat.delete_chat_messages import DeleteChatMessagesUseCase
from filomesa.usecase.chat.delete_chat_session import DeleteChatSessionUseCase
from filomesa.usecase.chat.durable_action_heartbeat import UnitOfWorkFactory
from filomesa.usecase.chat.get_chat_history import GetChatHistoryUseCase
from filomesa.usecase.chat.get_chat_session_metadata import GetChatSessionMetadataUseCase
from filomesa.usecase.chat.get_chat_session_statistics import GetChatSessionStatisticsUseCase
from filomesa.usecase.chat.get_runtime_history import (
    GetRuntimeHistoryUseCase,
    ProbeRuntimeHistoryUseCase,
)
from filomesa.usecase.chat.list_chat_sessions import ListChatSessionsUseCase
from filomesa.usecase.chat.save_chat_messages import SaveChatMessagesUseCase
from filomesa.usecase.chat.search_all_chat_messages import SearchAllChatMessagesUseCase
from filomesa.usecase.chat.search_chat_messages import SearchChatMessagesUseCase
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase
from filomesa.usecase.chat.stop_persisted_stream import StopPersistedStreamUseCase
from filomesa.usecase.system_one.system_one import SystemOneUseCase


async def get_chat_domain_service(
    chat_service: ChatServiceInterface = Depends(get_chat_service),
) -> ChatDomainService:
    """Dependency provider for ChatDomainService."""
    return ChatDomainService(chat_service)


async def get_list_models_usecase(
    chat_domain_service: ChatDomainService = Depends(get_chat_domain_service),
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    litellm_catalog: LiteLLMContextCatalogLookup | None = Depends(get_optional_litellm_context_catalog_client),
    provider_model_list_cache: ProviderModelListCacheInterface = Depends(get_provider_model_list_cache),
) -> ListModelsUseCase:
    """Dependency provider for ListModelsUseCase."""
    return ListModelsUseCase(
        chat_domain_service,
        provider_registry,
        uow,
        litellm_catalog,
        provider_model_list_cache,
    )


async def get_list_model_catalog_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
    litellm_catalog: LiteLLMContextCatalogLookup | None = Depends(get_optional_litellm_context_catalog_client),
) -> ListModelCatalogUseCase:
    """Dependency provider for ListModelCatalogUseCase."""
    return ListModelCatalogUseCase(uow, provider_registry, litellm_catalog)


async def get_copy_model_annotation_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
) -> CopyModelAnnotationUseCase:
    """Dependency provider for CopyModelAnnotationUseCase."""
    return CopyModelAnnotationUseCase(uow, provider_registry)


async def get_chat_completion_usecase(
    chat_domain_service: ChatDomainService = Depends(get_chat_domain_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    storage: MediaStorageInterface = Depends(get_storage_service),
    provider_registry: ProviderRegistryInterface | None = Depends(get_provider_registry),
) -> ChatCompletionUseCase:
    """Dependency provider for ChatCompletionUseCase."""

    def provider_chat_domain_service_factory(provider: LLMProviderInterface) -> ChatDomainService:
        return ChatDomainService(ChatServiceImpl(provider))

    return ChatCompletionUseCase(
        chat_domain_service,
        provider_registry,
        provider_chat_domain_service_factory=provider_chat_domain_service_factory,
        uow=uow,
        storage=storage,
    )


async def get_system_one_usecase(
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
    list_models: ListModelsUseCase = Depends(get_list_models_usecase),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    storage: MediaStorageInterface = Depends(get_storage_service),
) -> SystemOneUseCase:
    """Dependency provider for SystemOneUseCase."""
    return SystemOneUseCase(provider_registry, list_models, uow, storage)


async def get_list_chat_sessions_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ListChatSessionsUseCase:
    """Dependency provider for ListChatSessionsUseCase."""
    return ListChatSessionsUseCase(uow)


async def get_get_chat_history_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetChatHistoryUseCase:
    """Dependency provider for GetChatHistoryUseCase."""
    return GetChatHistoryUseCase(uow)


async def get_runtime_history_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetRuntimeHistoryUseCase:
    return GetRuntimeHistoryUseCase(uow)


async def get_probe_runtime_history_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ProbeRuntimeHistoryUseCase:
    return ProbeRuntimeHistoryUseCase(uow)


async def get_get_chat_session_metadata_usecase(
    chat_session_query: ChatSessionQueryRepositoryInterface = Depends(get_chat_session_query),
) -> GetChatSessionMetadataUseCase:
    """Dependency provider for GetChatSessionMetadataUseCase."""
    return GetChatSessionMetadataUseCase(chat_session_query)


async def get_get_chat_session_statistics_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetChatSessionStatisticsUseCase:
    """Dependency provider for GetChatSessionStatisticsUseCase."""
    return GetChatSessionStatisticsUseCase(uow)


async def get_delete_chat_session_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    storage: MediaStorageInterface = Depends(get_storage_service),
) -> DeleteChatSessionUseCase:
    """Dependency provider for DeleteChatSessionUseCase."""
    return DeleteChatSessionUseCase(uow, storage)


async def get_save_chat_messages_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    storage: MediaStorageInterface = Depends(get_storage_service),
    settings: Settings = Depends(get_settings),
) -> SaveChatMessagesUseCase:
    """Dependency provider for SaveChatMessagesUseCase."""
    return SaveChatMessagesUseCase(uow, storage, settings.media)


async def get_update_chat_session_title_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
) -> UpdateChatSessionTitleUseCase:
    """Dependency provider for UpdateChatSessionTitleUseCase."""
    return UpdateChatSessionTitleUseCase(uow)


async def get_stream_running_models_usecase(
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
    provider_model_list_cache: ProviderModelListCacheInterface = Depends(get_provider_model_list_cache),
) -> StreamRunningModelsUseCase:
    """Dependency provider for StreamRunningModelsUseCase."""
    return StreamRunningModelsUseCase(provider_registry, provider_model_list_cache)


async def get_load_model_usecase(
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
) -> LoadModelUseCase:
    """Dependency provider for LoadModelUseCase."""
    return LoadModelUseCase(provider_registry)


async def get_unload_model_usecase(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
) -> UnloadModelUseCase:
    """Dependency provider for UnloadModelUseCase."""
    return UnloadModelUseCase(uow=uow, provider_registry=provider_registry)


async def get_delete_chat_message_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    storage: MediaStorageInterface = Depends(get_storage_service),
) -> DeleteChatMessageUseCase:
    """Dependency provider for DeleteChatMessageUseCase."""
    return DeleteChatMessageUseCase(uow, storage)


async def get_delete_chat_messages_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    storage: MediaStorageInterface = Depends(get_storage_service),
) -> DeleteChatMessagesUseCase:
    """Dependency provider for DeleteChatMessagesUseCase."""
    return DeleteChatMessagesUseCase(uow, storage)


async def get_search_chat_messages_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> SearchChatMessagesUseCase:
    """Dependency provider for SearchChatMessagesUseCase."""
    return SearchChatMessagesUseCase(uow)


async def get_search_all_chat_messages_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> SearchAllChatMessagesUseCase:
    """Dependency provider for SearchAllChatMessagesUseCase."""
    return SearchAllChatMessagesUseCase(uow)


async def get_send_chat_message_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    uow_factory: UnitOfWorkFactory = Depends(get_background_runtime_write_unit_of_work_factory),
    storage: MediaStorageInterface = Depends(get_storage_service),
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
    settings: Settings = Depends(get_settings),
    background_task_supervisor: BackgroundTaskSupervisor | None = Depends(get_background_task_supervisor),
    stream_registry: ChatStreamRegistryInterface = Depends(get_chat_stream_registry),
    resource_supervisor: RuntimeResourceSupervisorInterface = Depends(get_runtime_resource_supervisor),
) -> SendChatMessageUseCase:
    """Dependency provider for SendChatMessageUseCase."""
    return SendChatMessageUseCase(
        uow,
        storage,
        provider_registry,
        settings.media,
        settings.chat_streaming.abort_persist_timeout_seconds,
        stream_registry=stream_registry,
        uow_factory=uow_factory,
        resource_supervisor=resource_supervisor,
        background_task_supervisor=background_task_supervisor,
    )


async def get_stop_persisted_stream_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    stream_registry: ChatStreamRegistryInterface = Depends(get_chat_stream_registry),
) -> StopPersistedStreamUseCase:
    """Dependency provider for StopPersistedStreamUseCase."""
    return StopPersistedStreamUseCase(uow, stream_registry)


async def get_continue_assistant_message_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    uow_factory: UnitOfWorkFactory = Depends(get_background_runtime_write_unit_of_work_factory),
    storage: MediaStorageInterface = Depends(get_storage_service),
    provider_registry: ProviderRegistryInterface = Depends(get_provider_registry),
    settings: Settings = Depends(get_settings),
    stream_registry: ChatStreamRegistryInterface = Depends(get_chat_stream_registry),
    resource_supervisor: RuntimeResourceSupervisorInterface = Depends(get_runtime_resource_supervisor),
) -> ContinueAssistantMessageUseCase:
    """Dependency provider for ContinueAssistantMessageUseCase."""
    return ContinueAssistantMessageUseCase(
        uow,
        storage,
        provider_registry,
        settings.media,
        settings.chat_streaming.abort_persist_timeout_seconds,
        stream_registry=stream_registry,
        uow_factory=uow_factory,
        resource_supervisor=resource_supervisor,
    )

from collections.abc import AsyncGenerator, Callable

import httpx2
from fastapi import Depends, FastAPI, Request
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.auth.config import AuthConfigInterface
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.repositories.auth_session_repository import AuthSessionRepositoryInterface
from filomesa.domain.repositories.chat_message_command import ChatMessageCommandRepositoryInterface
from filomesa.domain.repositories.chat_message_query import ChatMessageQueryRepositoryInterface
from filomesa.domain.repositories.chat_session_command import ChatSessionCommandRepositoryInterface
from filomesa.domain.repositories.chat_session_query import ChatSessionQueryRepositoryInterface
from filomesa.domain.repositories.refresh_session_repository import RefreshSessionRepositoryInterface
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.repositories.user_setting_query import UserSettingQueryRepositoryInterface
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenServiceInterface
from filomesa.domain.services.chat_service import ChatServiceInterface
from filomesa.domain.services.chat_stream_registry import ChatStreamRegistryInterface
from filomesa.domain.services.encryption_service import EncryptionServiceInterface
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogAdmin
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.services.refresh_token_service import RefreshTokenServiceInterface
from filomesa.domain.services.runtime_resource_supervisor import RuntimeResourceSupervisorInterface
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.provisioning import DatabaseProvisioningManager
from filomesa.infrastructure.database.repositories.api_key import ApiKeyRepository
from filomesa.infrastructure.database.repositories.auth_session import AuthSessionRepository
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.refresh_session import RefreshSessionRepository
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.repositories.user_setting import UserSettingRepositoryImpl
from filomesa.infrastructure.database.runtime_write_contract import (
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
)
from filomesa.infrastructure.database.unit_of_work import (
    RuntimeWriteUnitOfWork,
    RuntimeWriteUnitOfWorkIssuer,
)
from filomesa.infrastructure.dependencies import get_unit_of_work as get_unit_of_work
from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor
from filomesa.infrastructure.server.runtime_resource_supervisor import AppStateRuntimeResourceSupervisor
from filomesa.infrastructure.services.github_release_source import GitHubReleaseSource
from filomesa.presentation.runtime_route_registration import (
    PublicRuntimeWriteRegistrationProof,
    require_public_runtime_write_registration,
)


async def get_database(request: Request) -> AsyncGenerator[AsyncSession]:
    """Get database session from app state.

    Note: Database sessions are not cached because:
    - Each request needs its own isolated DB session
    - Sessions must be properly closed after request completion
    - Connection pooling is handled by the DB engine (stored in app.state)
    """
    db_manager = request.app.state.db_manager
    async with AsyncSession(db_manager.engine) as session:
        yield session


def get_openai_client(request: Request) -> AsyncOpenAI:
    """Get OpenAI client from app state."""
    return request.app.state.openai_client


async def get_user_repository(db: AsyncSession = Depends(get_database)) -> UserRepositoryInterface:
    """Get user repository dependency."""
    return UserRepository(db)


async def get_user_by_id_query(db: AsyncSession = Depends(get_database)) -> UserByIdQueryRepositoryInterface:
    """Get user by ID query repository dependency."""
    return UserRepository(db)


async def get_api_key_repository(db: AsyncSession = Depends(get_database)) -> ApiKeyRepositoryInterface:
    """Get API key repository dependency."""
    return ApiKeyRepository(db)


async def get_refresh_session_repository(db: AsyncSession = Depends(get_database)) -> RefreshSessionRepositoryInterface:
    """Get refresh session repository dependency."""
    return RefreshSessionRepository(db)


async def get_auth_session_repository(db: AsyncSession = Depends(get_database)) -> AuthSessionRepositoryInterface:
    """Get auth session repository dependency."""
    return AuthSessionRepository(db)


async def get_chat_session_query(db: AsyncSession = Depends(get_database)) -> ChatSessionQueryRepositoryInterface:
    """Get chat session query repository dependency."""
    return ChatSessionRepositoryImpl(db)


async def get_chat_session_command(
    db: AsyncSession = Depends(get_database),
) -> ChatSessionCommandRepositoryInterface:
    """Get chat session command repository dependency."""
    return ChatSessionRepositoryImpl(db)


async def get_chat_message_query(db: AsyncSession = Depends(get_database)) -> ChatMessageQueryRepositoryInterface:
    """Get chat message query repository dependency."""
    return ChatMessageRepositoryImpl(db)


async def get_chat_message_command(
    db: AsyncSession = Depends(get_database),
) -> ChatMessageCommandRepositoryInterface:
    """Get chat message command repository dependency."""
    return ChatMessageRepositoryImpl(db)


async def get_user_setting_repository(
    db: AsyncSession = Depends(get_database),
) -> UserSettingRepositoryImpl:
    """Get user setting repository dependency."""
    return UserSettingRepositoryImpl(db)


async def get_user_setting_query(
    db: AsyncSession = Depends(get_database),
) -> UserSettingQueryRepositoryInterface:
    """Get user setting query repository dependency."""
    return UserSettingRepositoryImpl(db)


def get_encryption_service(request: Request) -> EncryptionServiceInterface:
    """Get encryption service dependency."""
    return request.app.state.encryption_service


def get_chat_service(request: Request) -> ChatServiceInterface:
    """Get chat service dependency."""
    return request.app.state.chat_service


def get_background_task_supervisor(request: Request) -> BackgroundTaskSupervisor | None:
    """Get optional background task supervisor dependency."""
    return getattr(request.app.state, "background_task_supervisor", None)


def get_runtime_resource_supervisor(request: Request) -> RuntimeResourceSupervisorInterface:
    """Get the process-level runtime-resource fatal handoff sink."""
    supervisor = getattr(request.app.state, "runtime_resource_supervisor", None)
    if supervisor is not None:
        return supervisor
    return AppStateRuntimeResourceSupervisor(request.app.state)


def get_chat_stream_registry(request: Request) -> ChatStreamRegistryInterface:
    """Get the process-local chat stream stop/finalize registry dependency."""
    registry = getattr(request.app.state, "chat_stream_registry", None)
    if registry is None:
        from filomesa.domain.errors.codes import ServerErrorCode
        from filomesa.domain.errors.exceptions import AppException

        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "chat_stream_registry not initialized")
    return registry


def get_provider_registry(request: Request) -> ProviderRegistryInterface:
    """Get provider registry dependency."""
    registry = getattr(request.app.state, "provider_registry", None)
    if registry is None:
        from filomesa.domain.errors.codes import ServerErrorCode
        from filomesa.domain.errors.exceptions import AppException

        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "provider_registry not initialized")
    return registry


def get_httpx_client(request: Request) -> httpx2.AsyncClient:
    """Get shared httpx client dependency."""
    return request.app.state.httpx_client


def get_github_release_source(request: Request) -> GitHubReleaseSource:
    """Return the process-shared cached GitHub release source."""
    source = getattr(request.app.state, "github_release_source", None)
    if source is None:
        source = GitHubReleaseSource(get_httpx_client(request))
        request.app.state.github_release_source = source
    return source


def get_litellm_context_catalog_client(request: Request) -> LiteLLMContextCatalogAdmin:
    """Get the process-shared LiteLLM catalog client dependency."""
    client = getattr(request.app.state, "litellm_context_catalog_client", None)
    if client is None:
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "litellm_context_catalog_client not initialized")
    return client


def get_auth_config(request: Request) -> AuthConfigInterface:
    """Get auth config dependency."""
    return request.app.state.auth_config


def get_refresh_token_service(request: Request) -> RefreshTokenServiceInterface:
    """Get refresh token service dependency."""
    return request.app.state.refresh_token_service


def get_auth_session_token_service(request: Request) -> AuthSessionTokenServiceInterface:
    return request.app.state.auth_session_token_service


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_database_provisioning_manager(request: Request) -> DatabaseProvisioningManager:
    return request.app.state.database_provisioning_manager


def get_database_manager(request: Request) -> DatabaseManager:
    return request.app.state.db_manager


def get_public_runtime_write_unit_of_work(
    request: Request,
    registration: PublicRuntimeWriteRegistrationProof = Depends(require_public_runtime_write_registration),
) -> RuntimeWriteUnitOfWork:
    """Get the only public Unit of Work capable of protected DB writes."""
    if getattr(request.app.state, "runtime_ready", False) is not True:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Runtime is not ready for public writes")
    db_manager = request.app.state.db_manager
    settings: Settings = request.app.state.settings

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    issuer = RuntimeWriteUnitOfWorkIssuer(
        session_factory,
        settings.runtime_write.epoch_token,
        RuntimeWriteOwnerProof(
            issuer_id=RuntimeWriteIssuerId.PUBLIC,
            identity=(f"{registration.endpoint_id.value}:{registration.method.value}:{registration.path_template}"),
        ),
    )
    return issuer.issue()


def get_background_runtime_write_unit_of_work_factory(request: Request) -> Callable[[], RuntimeWriteUnitOfWork]:
    """Build isolated runtime-write transactions for request-owned background work."""
    db_manager = request.app.state.db_manager
    settings: Settings = request.app.state.settings

    def uow_factory() -> RuntimeWriteUnitOfWork:
        def session_factory() -> AsyncSession:
            return AsyncSession(db_manager.engine)

        return RuntimeWriteUnitOfWorkIssuer(
            session_factory,
            settings.runtime_write.epoch_token,
            RuntimeWriteOwnerProof(
                issuer_id=RuntimeWriteIssuerId.BACKGROUND,
                identity="request-owned-stream-background",
            ),
        ).issue()

    return uow_factory


def create_recovery_runtime_write_unit_of_work_factory(app: FastAPI) -> Callable[[], RuntimeWriteUnitOfWork]:
    """Build isolated runtime-write transactions for mandatory startup recovery."""
    db_manager = app.state.db_manager
    settings: Settings = app.state.settings

    def uow_factory() -> RuntimeWriteUnitOfWork:
        def session_factory() -> AsyncSession:
            return AsyncSession(db_manager.engine)

        return RuntimeWriteUnitOfWorkIssuer(
            session_factory,
            settings.runtime_write.epoch_token,
            RuntimeWriteOwnerProof(
                issuer_id=RuntimeWriteIssuerId.RECOVERY,
                identity="mandatory-startup-recovery",
            ),
        ).issue()

    return uow_factory

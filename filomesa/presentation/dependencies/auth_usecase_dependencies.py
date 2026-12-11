from fastapi import Depends, Request

from filomesa.domain.auth.config import AuthConfigInterface
from filomesa.domain.repositories.local_credential_repository import (
    LocalCredentialAuthenticationQueryInterface,
)
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService
from filomesa.presentation.dependencies.api_key_usecase_dependencies import get_api_key_domain_service
from filomesa.presentation.dependencies.domain_service_dependencies import (
    get_auth_session_token_domain_service,
    get_login_password_domain_service,
    get_refresh_token_domain_service,
)
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_auth_config,
    get_unit_of_work,
    get_user_by_id_query,
)
from filomesa.presentation.dependencies.local_credential_dependencies import get_local_credential_repository
from filomesa.usecase.auth import (
    AuthenticateUserUseCase,
    GetCurrentUserUseCase,
    IssueBrowserSessionUseCase,
    ListAuthSessionsUseCase,
    LogoutAllUseCase,
    LogoutUseCase,
    RefreshTokenUseCase,
    RevokeAuthSessionUseCase,
)


async def get_get_current_user_usecase(
    user_by_id_query: UserByIdQueryRepositoryInterface = Depends(get_user_by_id_query),
    api_key_domain_service: ApiKeyDomainService = Depends(get_api_key_domain_service),
    auth_session_token_domain_service: AuthSessionTokenDomainService = Depends(get_auth_session_token_domain_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetCurrentUserUseCase:
    """Dependency provider for GetCurrentUserUseCase."""
    return GetCurrentUserUseCase(user_by_id_query, api_key_domain_service, auth_session_token_domain_service, uow)


async def get_issue_browser_session_usecase(
    auth_session_token_domain_service: AuthSessionTokenDomainService = Depends(get_auth_session_token_domain_service),
    refresh_token_domain_service: RefreshTokenDomainService = Depends(get_refresh_token_domain_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    auth_config: AuthConfigInterface = Depends(get_auth_config),
) -> IssueBrowserSessionUseCase:
    """Build the authentication-method-independent browser session issuer."""
    return IssueBrowserSessionUseCase(
        uow,
        auth_session_token_domain_service,
        refresh_token_domain_service,
        auth_config.access_session_expire_seconds,
        auth_config.refresh_token_expire_seconds,
    )


async def get_authenticate_user_usecase(
    request: Request,
    local_credentials: LocalCredentialAuthenticationQueryInterface = Depends(get_local_credential_repository),
    password_domain_service: PasswordDomainService = Depends(get_login_password_domain_service),
    session_issuer: IssueBrowserSessionUseCase = Depends(get_issue_browser_session_usecase),
) -> AuthenticateUserUseCase:
    """Dependency provider for AuthenticateUserUseCase."""
    return AuthenticateUserUseCase(
        local_credentials,
        password_domain_service,
        session_issuer,
        request.app.state.login_admission,
        request.app.state.dummy_password_hash,
    )


async def get_refresh_token_usecase(
    auth_session_token_domain_service: AuthSessionTokenDomainService = Depends(get_auth_session_token_domain_service),
    refresh_token_domain_service: RefreshTokenDomainService = Depends(get_refresh_token_domain_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
    auth_config: AuthConfigInterface = Depends(get_auth_config),
) -> RefreshTokenUseCase:
    """Dependency provider for RefreshTokenUseCase."""
    return RefreshTokenUseCase(
        auth_session_token_domain_service,
        refresh_token_domain_service,
        uow,
        auth_config.access_session_expire_seconds,
        auth_config.refresh_token_expire_seconds,
    )


async def get_logout_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> LogoutUseCase:
    """Dependency provider for LogoutUseCase."""
    return LogoutUseCase(uow)


async def get_list_auth_sessions_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ListAuthSessionsUseCase:
    """Dependency provider for ListAuthSessionsUseCase."""
    return ListAuthSessionsUseCase(uow)


async def get_revoke_auth_session_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> RevokeAuthSessionUseCase:
    """Dependency provider for RevokeAuthSessionUseCase."""
    return RevokeAuthSessionUseCase(uow)


async def get_logout_all_usecase(
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> LogoutAllUseCase:
    """Dependency provider for LogoutAllUseCase."""
    return LogoutAllUseCase(uow)

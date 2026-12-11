"""Dependency providers for domain services cached on app.state."""

from collections.abc import Callable

from fastapi import Depends, Request

from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.auth_session_token_service import (
    AuthSessionTokenDomainService,
    AuthSessionTokenServiceInterface,
)
from filomesa.domain.services.encryption_service import EncryptionDomainService, EncryptionServiceInterface
from filomesa.domain.services.password_service import (
    PasswordDomainService,
    PasswordHasherInterface,
    PasswordServiceInterface,
)
from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService, RefreshTokenServiceInterface
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_api_key_repository,
    get_auth_session_token_service,
    get_encryption_service,
    get_refresh_token_service,
    get_user_repository,
)
from filomesa.presentation.dependencies.password_dependencies import (
    get_login_password_hasher,
    get_password_hasher,
    get_password_service,
)


def _get_state_singleton[T](request: Request, cache_key: str, factory: Callable[[], T]) -> T:
    """Return a singleton-like dependency stored on app.state."""
    state = request.app.state
    dependency = getattr(state, cache_key, None)
    if dependency is None:
        dependency = factory()
        setattr(state, cache_key, dependency)
    return dependency


async def get_password_domain_service(
    request: Request,
    password_service: PasswordServiceInterface = Depends(get_password_service),
    password_hasher: PasswordHasherInterface = Depends(get_password_hasher),
) -> PasswordDomainService:
    """Get PasswordDomainService with shared app.state cache."""
    return _get_state_singleton(
        request,
        "password_domain_service",
        lambda: PasswordDomainService(password_service, password_hasher),
    )


async def get_login_password_domain_service(
    request: Request,
    password_service: PasswordServiceInterface = Depends(get_password_service),
    password_hasher: PasswordHasherInterface = Depends(get_login_password_hasher),
) -> PasswordDomainService:
    """Build the password domain service backed by the isolated login pool."""
    return _get_state_singleton(
        request,
        "login_password_domain_service",
        lambda: PasswordDomainService(password_service, password_hasher),
    )


async def get_encryption_domain_service(
    request: Request,
    encryption_service: EncryptionServiceInterface = Depends(get_encryption_service),
) -> EncryptionDomainService:
    """Get EncryptionDomainService with shared app.state cache."""
    return _get_state_singleton(
        request,
        "encryption_domain_service",
        lambda: EncryptionDomainService(encryption_service),
    )


async def get_refresh_token_domain_service(
    request: Request,
    refresh_token_service: RefreshTokenServiceInterface = Depends(get_refresh_token_service),
) -> RefreshTokenDomainService:
    """Get RefreshTokenDomainService with shared app.state cache."""
    return _get_state_singleton(
        request,
        "refresh_token_domain_service",
        lambda: RefreshTokenDomainService(refresh_token_service),
    )


async def get_auth_session_token_domain_service(
    request: Request,
    auth_session_token_service: AuthSessionTokenServiceInterface = Depends(get_auth_session_token_service),
) -> AuthSessionTokenDomainService:
    """Get AuthSessionTokenDomainService with shared app.state cache."""
    return _get_state_singleton(
        request,
        "auth_session_token_domain_service",
        lambda: AuthSessionTokenDomainService(auth_session_token_service),
    )


async def get_api_key_domain_service(
    request: Request,
    api_key_repository: ApiKeyRepositoryInterface = Depends(get_api_key_repository),
    user_repository: UserRepositoryInterface = Depends(get_user_repository),
    encryption_service: EncryptionServiceInterface = Depends(get_encryption_service),
) -> ApiKeyDomainService:
    """Get ApiKeyDomainService for the current request.

    This service depends on request-scoped repositories backed by the active
    SQLAlchemy session, so it must not be cached on app.state.
    """
    encryption_domain_service = await get_encryption_domain_service(
        request=request,
        encryption_service=encryption_service,
    )
    return ApiKeyDomainService(
        api_key_repository,
        user_repository,
        encryption_domain_service,
    )

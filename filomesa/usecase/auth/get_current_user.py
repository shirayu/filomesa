"""Get current user use case."""

from datetime import datetime
from enum import StrEnum

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.domain.value_objects.auth_session_token import PlainAuthSessionToken
from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshSessionId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class AuthMethod(StrEnum):
    """Authentication methods accepted by current-user resolution."""

    SESSION = "session"
    API_KEY = "api_key"


class AuthCredentialSource(StrEnum):
    """Credential transport source used to constrain accepted auth methods."""

    HEADER = "header"
    COOKIE = "cookie"


class GetCurrentUserUseCaseRequest(UseCaseRequest):
    token: str
    credential_source: AuthCredentialSource = AuthCredentialSource.HEADER


class GetCurrentUserUseCaseResponse(UseCaseResponse):
    user: User
    auth_method: AuthMethod = AuthMethod.SESSION
    api_key_scope: UserRole | None = None
    session_expires_at: datetime | None = None
    auth_session_id: AuthSessionId | None = None
    refresh_session_id: RefreshSessionId | None = None


class GetCurrentUserUseCase(BaseUseCase[GetCurrentUserUseCaseRequest, GetCurrentUserUseCaseResponse]):
    """Use case for getting current user from a session token or API key."""

    def __init__(
        self,
        user_by_id_query: UserByIdQueryRepositoryInterface,
        api_key_domain_service: ApiKeyDomainService,
        auth_session_token_domain_service: AuthSessionTokenDomainService,
        uow: UnitOfWorkInterface,
    ) -> None:
        """Initialize use case.

        Args:
            user_by_id_query: User by ID query repository interface
            api_key_domain_service: API key domain service
            auth_session_token_domain_service: Session token hashing service
            uow: Unit of work for session lookup and touch updates
        """
        self._user_by_id_query = user_by_id_query
        self._api_key_domain_service = api_key_domain_service
        self._auth_session_token_domain_service = auth_session_token_domain_service
        self._uow = uow

    async def execute(self, request: GetCurrentUserUseCaseRequest) -> GetCurrentUserUseCaseResponse:
        """Execute get current user use case.

        Args:
            request: Request containing the token

        Returns:
            Response containing the user

        Raises:
            AppException: If token is invalid or user not found
        """
        token = request.token.strip()
        if not token:
            raise AppException(AuthErrorCode.TOKEN_MISSING)

        if request.credential_source == AuthCredentialSource.HEADER:
            user_from_api_key = await self._try_get_user_from_api_key(token)
            if user_from_api_key:
                user, api_key_scope = user_from_api_key
                return GetCurrentUserUseCaseResponse(
                    user=user,
                    auth_method=AuthMethod.API_KEY,
                    api_key_scope=api_key_scope,
                )

        session_result = await self._try_get_user_from_session(token)
        if session_result:
            user, session_expires_at, auth_session_id, refresh_session_id = session_result
            return GetCurrentUserUseCaseResponse(
                user=user,
                auth_method=AuthMethod.SESSION,
                session_expires_at=session_expires_at,
                auth_session_id=auth_session_id,
                refresh_session_id=refresh_session_id,
            )

        raise AppException(AuthErrorCode.TOKEN_INVALID)

    async def _try_get_user_from_session(
        self, token: str
    ) -> tuple[User, datetime, AuthSessionId | None, RefreshSessionId | None] | None:
        try:
            plain_token = PlainAuthSessionToken.validate(token)
        except AppException:
            return None

        token_hash = self._auth_session_token_domain_service.hash_token(plain_token)
        async with self._uow:
            now = await self._uow.database_clock.get_now()
            auth_session = await self._uow.auth_session.get_by_token_hash(token_hash)
            if auth_session is None:
                return None
            if auth_session.is_revoked():
                raise AppException(AuthErrorCode.TOKEN_INVALID)
            if auth_session.is_expired(now):
                raise AppException(AuthErrorCode.TOKEN_EXPIRED)

            user = await self._uow.user_by_id_query.get_user_by_id(auth_session.user_id)
            if user is None:
                return None

            if not user.is_active_at(now):
                raise AppException(AuthErrorCode.USER_INACTIVE)

            auth_session_id = auth_session.id
            if auth_session_id is not None and auth_session.should_persist_last_seen(now):
                await self._uow.auth_session.touch_last_seen(auth_session_id, now)
            await self._uow.commit()

        return user, auth_session.expires_at, auth_session.id, auth_session.refresh_session_id

    async def _try_get_user_from_api_key(self, token: str) -> tuple[User, UserRole] | None:
        try:
            api_key = await self._api_key_domain_service.authenticate_api_key(token)
        except AppException as exc:
            raise AppException(AuthErrorCode.TOKEN_INVALID, str(exc)) from exc

        if api_key is None:
            return None

        async with self._uow:
            now = await self._uow.database_clock.get_now()
            user = await self._uow.user_by_id_query.get_user_by_id(api_key.created_by)
            if user is None:
                return None
            if not user.is_active_at(now):
                raise AppException(AuthErrorCode.USER_INACTIVE)
            return user, api_key.scope

"""Refresh token use case."""

from datetime import datetime, timedelta

from filomesa.domain.constants import SecuritySettings
from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService
from filomesa.domain.value_objects.identifiers import (
    DurationSeconds,
    RefreshSessionId,
    generate_auth_session_id,
    generate_refresh_session_id,
)
from filomesa.domain.value_objects.refresh_token import PlainRefreshToken, RefreshTokenHash
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

_GRACE_SECONDS = SecuritySettings.REFRESH_TOKEN_REUSE_GRACE_SECONDS


class RefreshTokenUseCaseRequest(UseCaseRequest):
    plain_refresh_token: str


class RefreshTokenUseCaseResponse(UseCaseResponse):
    plain_session_token: str
    session_expires_at: datetime
    plain_refresh_token: str


class RefreshTokenUseCase(BaseUseCase[RefreshTokenUseCaseRequest, RefreshTokenUseCaseResponse]):
    """Use case for rotating a refresh session and issuing a new access token."""

    def __init__(
        self,
        auth_session_token_domain_service: AuthSessionTokenDomainService,
        refresh_token_domain_service: RefreshTokenDomainService,
        uow: UnitOfWorkInterface,
        access_session_expire_seconds: DurationSeconds,
        refresh_token_expire_seconds: DurationSeconds,
    ) -> None:
        self._auth_session_token_domain_service = auth_session_token_domain_service
        self._refresh_token_domain_service = refresh_token_domain_service
        self._uow = uow
        self._access_session_expire_seconds = access_session_expire_seconds
        self._refresh_token_expire_seconds = refresh_token_expire_seconds

    def _parse_token(self, raw: str) -> PlainRefreshToken:
        try:
            return PlainRefreshToken.validate(raw)
        except AppException as e:
            raise AppException(AuthErrorCode.TOKEN_INVALID) from e

    async def _handle_revoked_session(self, session: RefreshSession, now: datetime, uow: UnitOfWorkInterface) -> None:
        # Grace: if this session was just revoked, treat it as a concurrent-tab
        # race rather than a replay attack and skip family revocation.
        if session.revoked_at is not None and (now - session.revoked_at).total_seconds() <= _GRACE_SECONDS:
            raise AppException(AuthErrorCode.TOKEN_INVALID)
        # Older revoked session reuse → likely token theft → revoke entire family.
        await uow.refresh_session.revoke_family(session.token_family_id, now)
        await uow.auth_session_family_revoker.revoke_family(session.token_family_id, now)
        await uow.commit()
        raise AppException(AuthErrorCode.TOKEN_INVALID)

    async def _get_session_for_token(self, token_hash: RefreshTokenHash, uow: UnitOfWorkInterface) -> RefreshSession:
        session = await uow.refresh_session.get_by_token_hash(token_hash)
        if session is None:
            raise AppException(AuthErrorCode.TOKEN_INVALID)
        return session

    async def _validate_and_revoke_session(
        self, session: RefreshSession, now: datetime, uow: UnitOfWorkInterface
    ) -> RefreshSessionId:
        if session.is_revoked():
            await self._handle_revoked_session(session, now, uow)
        if session.is_expired(now):
            raise AppException(AuthErrorCode.TOKEN_EXPIRED)
        refresh_session_id = session.id
        if refresh_session_id is None:
            raise AppException(AuthErrorCode.TOKEN_INVALID)
        revoked = await uow.refresh_session.revoke(refresh_session_id, now)
        if not revoked:
            raise AppException(AuthErrorCode.TOKEN_INVALID)
        return refresh_session_id

    async def _lock_active_user(self, uow: UnitOfWorkInterface, session: RefreshSession, now: datetime) -> User:
        user = await uow.user_by_id_query.get_user_by_id_for_update(session.user_id)
        if user is None:
            raise AppException(AuthErrorCode.USER_NOT_FOUND)
        if not user.is_active_at(now):
            raise AppException(AuthErrorCode.USER_INACTIVE)
        if user.id is None:
            raise AppException(AuthErrorCode.USER_ID_MISSING)
        return user

    async def execute(self, request: RefreshTokenUseCaseRequest) -> RefreshTokenUseCaseResponse:
        plain_token = self._parse_token(request.plain_refresh_token)
        token_hash = self._refresh_token_domain_service.hash_token(plain_token)

        async with self._uow:
            now = await self._uow.database_clock.get_now()
            session = await self._get_session_for_token(token_hash, self._uow)
            user = await self._lock_active_user(self._uow, session, now)
            refresh_session_id = await self._validate_and_revoke_session(session, now, self._uow)
            assert user.id is not None

            await self._uow.auth_session_family_revoker.revoke_family(session.token_family_id, now)
            plain_session_token, session_token_hash = self._auth_session_token_domain_service.create_token_pair()
            session_expires_at = now + timedelta(seconds=self._access_session_expire_seconds)

            new_plain_token, new_token_hash = self._refresh_token_domain_service.create_token_pair()
            refresh_expires_at = now + timedelta(seconds=self._refresh_token_expire_seconds)
            new_session = RefreshSession(
                id=generate_refresh_session_id(),
                user_id=user.id,
                token_hash=RefreshTokenHash.validate(str(new_token_hash)),
                token_family_id=session.token_family_id,
                expires_at=refresh_expires_at,
                rotated_from_id=refresh_session_id,
            )
            await self._uow.refresh_session.add(new_session)
            auth_session = AuthSession(
                id=generate_auth_session_id(),
                user_id=user.id,
                token_hash=session_token_hash,
                expires_at=session_expires_at,
                refresh_session_id=new_session.id,
                token_family_id=session.token_family_id,
            )
            await self._uow.auth_session.add(auth_session)
            await self._uow.commit()

        return RefreshTokenUseCaseResponse(
            plain_session_token=str(plain_session_token),
            session_expires_at=session_expires_at,
            plain_refresh_token=str(new_plain_token),
        )

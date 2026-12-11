"""Issue browser sessions after any authentication method has verified identity."""

from datetime import datetime, timedelta

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.auth_session_device_info import AuthSessionDeviceInfoDomainService
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenDomainService
from filomesa.domain.services.refresh_token_service import RefreshTokenDomainService
from filomesa.domain.value_objects.auth_session_device_info import AuthSessionDeviceInfo
from filomesa.domain.value_objects.identifiers import (
    DurationSeconds,
    UserId,
    generate_auth_session_id,
    generate_refresh_session_id,
    generate_refresh_token_family_id,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class IssueBrowserSessionUseCaseRequest(UseCaseRequest):
    """Identity already verified by an authentication method."""

    user_id: UserId
    user_agent: str | None = None


class IssueBrowserSessionUseCaseResponse(UseCaseResponse):
    """Issued browser tokens and the admitted application user."""

    user: User
    plain_session_token: str
    session_expires_at: datetime
    plain_refresh_token: str


class IssueBrowserSessionUseCase(BaseUseCase[IssueBrowserSessionUseCaseRequest, IssueBrowserSessionUseCaseResponse]):
    """Recheck account admission and atomically persist the browser session family."""

    def __init__(
        self,
        uow: UnitOfWorkInterface,
        auth_session_token_service: AuthSessionTokenDomainService,
        refresh_token_service: RefreshTokenDomainService,
        access_expire_seconds: DurationSeconds,
        refresh_expire_seconds: DurationSeconds,
    ) -> None:
        self._uow = uow
        self._auth_session_token_service = auth_session_token_service
        self._refresh_token_service = refresh_token_service
        self._access_expire_seconds = access_expire_seconds
        self._refresh_expire_seconds = refresh_expire_seconds

    async def execute(self, request: IssueBrowserSessionUseCaseRequest) -> IssueBrowserSessionUseCaseResponse:
        async with self._uow:
            now = await self._uow.database_clock.get_now()
            user = await self._uow.user_by_id_query.get_user_by_id_for_update(request.user_id)
            if user is None:
                raise AppException(AuthErrorCode.USER_NOT_FOUND)
            if not user.is_active_at(now):
                raise AppException(AuthErrorCode.USER_INACTIVE)

            plain_session_token, session_hash = self._auth_session_token_service.create_token_pair()
            plain_refresh_token, refresh_hash = self._refresh_token_service.create_token_pair()
            token_family_id = generate_refresh_token_family_id()
            session_expires_at = now + timedelta(seconds=self._access_expire_seconds)
            refresh_session = RefreshSession(
                id=generate_refresh_session_id(),
                user_id=request.user_id,
                token_hash=refresh_hash,
                token_family_id=token_family_id,
                expires_at=now + timedelta(seconds=self._refresh_expire_seconds),
            )
            auth_session = AuthSession(
                id=generate_auth_session_id(),
                user_id=request.user_id,
                token_hash=session_hash,
                expires_at=session_expires_at,
                refresh_session_id=refresh_session.id,
                token_family_id=token_family_id,
            )
            await self._uow.refresh_session_creator.add(refresh_session)
            await self._uow.auth_session_creator.add(auth_session)
            await self._uow.auth_session_device_info.add(
                AuthSessionDeviceInfo(
                    token_family_id=token_family_id,
                    device_label=AuthSessionDeviceInfoDomainService.derive_device_label(request.user_agent),
                    created_at=now,
                )
            )
            await self._uow.commit()

        return IssueBrowserSessionUseCaseResponse(
            user=user,
            plain_session_token=str(plain_session_token),
            session_expires_at=session_expires_at,
            plain_refresh_token=str(plain_refresh_token),
        )

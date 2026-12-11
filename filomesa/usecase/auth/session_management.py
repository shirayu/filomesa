"""Authenticated browser session management use cases."""

from datetime import datetime

from pydantic import BaseModel

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshTokenFamilyId, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class AuthSessionResponse(BaseModel):
    """Safe, token-free metadata for an active browser session."""

    auth_session_id: AuthSessionId
    created_at: datetime | None
    last_seen_at: datetime | None
    expires_at: datetime
    is_current: bool
    device_label: str | None


class ListAuthSessionsUseCaseRequest(UseCaseRequest):
    user_id: UserId
    current_auth_session_id: AuthSessionId


class ListAuthSessionsUseCaseResponse(UseCaseResponse):
    sessions: list[AuthSessionResponse]


class ListAuthSessionsUseCase(BaseUseCase[ListAuthSessionsUseCaseRequest, ListAuthSessionsUseCaseResponse]):
    """List active browser sessions owned by the authenticated user."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: ListAuthSessionsUseCaseRequest) -> ListAuthSessionsUseCaseResponse:
        async with self._uow:
            now = await self._uow.database_clock.get_now()
            sessions = await self._uow.auth_session_active_query.list_active_for_user(request.user_id, now)
            device_infos = await self._uow.auth_session_device_info.list_by_token_family_ids(
                [session.token_family_id for session in sessions if session.token_family_id is not None]
            )

        device_labels = {info.token_family_id: info.device_label for info in device_infos}

        return ListAuthSessionsUseCaseResponse(
            sessions=[
                self._to_response(session, request.current_auth_session_id, device_labels) for session in sessions
            ]
        )

    @staticmethod
    def _to_response(
        session: AuthSession,
        current_auth_session_id: AuthSessionId,
        device_labels: dict[RefreshTokenFamilyId, str | None],
    ) -> AuthSessionResponse:
        if session.id is None:
            raise AppException(AuthErrorCode.SESSION_NOT_FOUND)
        return AuthSessionResponse(
            auth_session_id=session.id,
            created_at=session.created_at,
            last_seen_at=session.last_seen_at,
            expires_at=session.expires_at,
            is_current=session.id == current_auth_session_id,
            device_label=device_labels.get(session.token_family_id) if session.token_family_id is not None else None,
        )


class RevokeAuthSessionUseCaseRequest(UseCaseRequest):
    user_id: UserId
    auth_session_id: AuthSessionId
    current_auth_session_id: AuthSessionId


class RevokeAuthSessionUseCaseResponse(UseCaseResponse):
    pass


class RevokeAuthSessionUseCase(BaseUseCase[RevokeAuthSessionUseCaseRequest, RevokeAuthSessionUseCaseResponse]):
    """Revoke one non-current browser session and its linked refresh session."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: RevokeAuthSessionUseCaseRequest) -> RevokeAuthSessionUseCaseResponse:
        async with self._uow:
            now = await self._uow.database_clock.get_now()
            session = await self._uow.auth_session_target.get_by_id(request.auth_session_id)
            if (
                session is None
                or session.user_id != request.user_id
                or request.auth_session_id == request.current_auth_session_id
                or not session.is_active(now)
            ):
                raise AppException(AuthErrorCode.SESSION_NOT_FOUND)

            revoked = await self._uow.auth_session_target.revoke(request.auth_session_id, now)
            if not revoked:
                raise AppException(AuthErrorCode.SESSION_NOT_FOUND)
            if session.refresh_session_id is not None:
                await self._uow.refresh_session_target_revoker.revoke(session.refresh_session_id, now)
            await self._uow.commit()

        return RevokeAuthSessionUseCaseResponse()


class LogoutAllUseCaseRequest(UseCaseRequest):
    user_id: UserId


class LogoutAllUseCaseResponse(UseCaseResponse):
    remaining_active_session_count: int


class LogoutAllUseCase(BaseUseCase[LogoutAllUseCaseRequest, LogoutAllUseCaseResponse]):
    """Revoke every browser auth and refresh session owned by a user."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: LogoutAllUseCaseRequest) -> LogoutAllUseCaseResponse:
        async with self._uow:
            now = await self._uow.database_clock.get_now()
            user = await self._uow.user_by_id_query.get_user_by_id_for_update(request.user_id)
            if user is None:
                raise AppException(AuthErrorCode.USER_NOT_FOUND)
            await self._uow.auth_session_user_revoker.revoke_all_for_user(request.user_id, now)
            await self._uow.refresh_session_user_revoker.revoke_all_for_user(request.user_id, now)
            await self._uow.commit()
        return LogoutAllUseCaseResponse(remaining_active_session_count=0)


__all__ = [
    "AuthSessionResponse",
    "ListAuthSessionsUseCase",
    "ListAuthSessionsUseCaseRequest",
    "ListAuthSessionsUseCaseResponse",
    "LogoutAllUseCase",
    "LogoutAllUseCaseRequest",
    "LogoutAllUseCaseResponse",
    "RevokeAuthSessionUseCase",
    "RevokeAuthSessionUseCaseRequest",
    "RevokeAuthSessionUseCaseResponse",
]

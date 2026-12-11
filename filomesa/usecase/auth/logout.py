"""Logout use case."""

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshSessionId, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class LogoutUseCaseRequest(UseCaseRequest):
    user_id: UserId
    auth_session_id: AuthSessionId
    refresh_session_id: RefreshSessionId | None = None


class LogoutUseCaseResponse(UseCaseResponse):
    remaining_active_session_count: int


class LogoutUseCase(BaseUseCase[LogoutUseCaseRequest, LogoutUseCaseResponse]):
    """Use case for logging out the current browser session only."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: LogoutUseCaseRequest) -> LogoutUseCaseResponse:
        async with self._uow:
            now = await self._uow.database_clock.get_now()
            user = await self._uow.user_by_id_query.get_user_by_id_for_update(request.user_id)
            if user is None:
                raise AppException(AuthErrorCode.USER_NOT_FOUND)
            auth_session = await self._uow.auth_session_target.get_by_id(request.auth_session_id)
            if auth_session is None or auth_session.user_id != request.user_id:
                raise AppException(AuthErrorCode.TOKEN_INVALID)
            if auth_session.refresh_session_id != request.refresh_session_id:
                raise AppException(AuthErrorCode.TOKEN_INVALID)
            await self._uow.auth_session_target.revoke(request.auth_session_id, now)
            if request.refresh_session_id is not None:
                await self._uow.refresh_session_target_revoker.revoke(request.refresh_session_id, now)
            remaining = await self._uow.auth_session_active_query.list_active_for_user(request.user_id, now)
            await self._uow.commit()
        return LogoutUseCaseResponse(remaining_active_session_count=len(remaining))

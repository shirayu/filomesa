"""Authenticated-user profile and password use cases."""

from datetime import UTC, datetime

from pydantic import EmailStr

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class UpdateProfileUseCaseRequest(UseCaseRequest):
    """Profile fields scoped to the authenticated user."""

    user_id: UserId
    username: str | None = None
    email: EmailStr | None = None


class UpdateProfileUseCaseResponse(UseCaseResponse):
    """Updated authenticated user profile."""

    user: User


class UpdateProfileUseCase(BaseUseCase[UpdateProfileUseCaseRequest, UpdateProfileUseCaseResponse]):
    """Update profile fields without accepting a client-supplied target ID."""

    def __init__(self, unit_of_work: UnitOfWorkInterface, password_service: PasswordDomainService):
        self._uow = unit_of_work
        self._password_service = password_service

    async def execute(self, request: UpdateProfileUseCaseRequest) -> UpdateProfileUseCaseResponse:
        async with self._uow:
            if await self._uow.user_by_id_query.get_user_by_id_for_update(request.user_id) is None:
                raise AppException(AuthErrorCode.USER_NOT_FOUND)
            user_domain_service = UserDomainService(self._uow.user, self._password_service, self._uow.local_credential)
            user = await user_domain_service.update_user(
                user_id=request.user_id,
                username=request.username,
                email=request.email,
            )
            await self._uow.commit()
            return UpdateProfileUseCaseResponse(user=user)


class ChangePasswordUseCaseRequest(UseCaseRequest):
    """Current and replacement passwords scoped to the authenticated user."""

    user_id: UserId
    current_password: str
    new_password: str


class ChangePasswordUseCaseResponse(UseCaseResponse):
    """Empty response for a successful password change."""


class ChangePasswordUseCase(BaseUseCase[ChangePasswordUseCaseRequest, ChangePasswordUseCaseResponse]):
    """Replace a password and revoke every authentication session atomically."""

    def __init__(self, unit_of_work: UnitOfWorkInterface, password_service: PasswordDomainService):
        self._uow = unit_of_work
        self._password_service = password_service

    async def execute(self, request: ChangePasswordUseCaseRequest) -> ChangePasswordUseCaseResponse:
        async with self._uow:
            user = await self._uow.user_by_id_query.get_user_by_id_for_update(request.user_id)
            current_hash = await self._uow.local_credential.get_password_hash_for_update(request.user_id)
            if user is None or current_hash is None:
                raise AppException(AuthErrorCode.USER_NOT_FOUND)
            if not await self._password_service.authenticate_password(request.current_password, current_hash):
                raise AppException(AuthErrorCode.INVALID_CREDENTIALS)

            new_hash = await self._password_service.create_secure_password_hash(request.new_password)
            await self._uow.local_credential.replace_password(request.user_id, new_hash, datetime.now(UTC))

            revoked_at = datetime.now(UTC)
            await self._uow.auth_session_user_revoker.revoke_all_for_user(request.user_id, revoked_at)
            await self._uow.refresh_session_user_revoker.revoke_all_for_user(request.user_id, revoked_at)
            await self._uow.api_key_user_revoker.deactivate_all_for_user(request.user_id)
            await self._uow.commit()
            return ChangePasswordUseCaseResponse()

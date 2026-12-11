"""Operator password reset through its database-owned capability."""

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.operator_password_reset_repository import OperatorPasswordResetOutcome
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class ResetPasswordUseCaseRequest(UseCaseRequest):
    username: str
    new_password: str


class ResetPasswordUseCaseResponse(UseCaseResponse):
    username: str


class ResetPasswordUseCase(BaseUseCase[ResetPasswordUseCaseRequest, ResetPasswordUseCaseResponse]):
    """Replace one local credential and revoke all of its auth sessions atomically."""

    def __init__(self, uow: UnitOfWorkInterface, password_service: PasswordDomainService) -> None:
        self._uow = uow
        self._password_service = password_service

    async def execute(self, request: ResetPasswordUseCaseRequest) -> ResetPasswordUseCaseResponse:
        password_hash = await self._password_service.create_secure_password_hash(request.new_password)
        async with self._uow:
            outcome = await self._uow.operator_password_reset.reset_password(
                username=request.username,
                password_hash=password_hash,
            )
            if outcome is not OperatorPasswordResetOutcome.OK:
                raise AppException(AuthErrorCode.USER_NOT_FOUND)
            await self._uow.commit()

        return ResetPasswordUseCaseResponse(username=request.username)

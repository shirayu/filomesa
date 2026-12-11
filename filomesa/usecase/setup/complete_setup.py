"""Runtime-callable setup completion use case shared by the API and CLI."""

import hashlib
import uuid

from pydantic import EmailStr, SecretStr

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.setup_completion_repository import SetupCompletionOutcome
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.identifiers import SetupClaimGeneration
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

_SAFE_REJECTION_MESSAGE = "The setup claim is invalid, expired, or already used."


class CompleteSetupUseCaseRequest(UseCaseRequest):
    """Same-origin request/CLI request contract for completing setup."""

    claim_generation: SetupClaimGeneration
    claim_token: SecretStr
    admin_username: str
    admin_email: EmailStr | None = None
    admin_password: SecretStr


class CompleteSetupUseCaseResponse(UseCaseResponse):
    """Non-secret confirmation returned after a successful completion."""

    admin_username: str


class CompleteSetupUseCase(BaseUseCase[CompleteSetupUseCaseRequest, CompleteSetupUseCaseResponse]):
    """Validate a setup claim and atomically create the first admin.

    Both the HTTP API handler and the headless CLI command build this same
    request shape and call this use case directly, so they share one
    validation path and one database transaction contract.
    """

    def __init__(self, unit_of_work: UnitOfWorkInterface, password_service: PasswordDomainService):
        self._uow = unit_of_work
        self._password_service = password_service

    async def execute(self, request: CompleteSetupUseCaseRequest) -> CompleteSetupUseCaseResponse:
        try:
            normalized_username = User.normalize_username(request.admin_username)
        except AppException as exc:
            raise AppException(SetupErrorCode.CLAIM_REJECTED, exc.message) from exc

        plain_password = request.admin_password.get_secret_value()
        try:
            User.validate_password_strength(plain_password)
        except ValueError as exc:
            raise AppException(SetupErrorCode.CLAIM_REJECTED, str(exc)) from exc

        token_digest = hashlib.sha256(request.claim_token.get_secret_value().encode("ascii")).hexdigest()

        async with self._uow:
            admission = await self._uow.setup_completion.admit(
                expected_generation=request.claim_generation,
                token_digest=token_digest,
            )
            await self._uow.commit()
            if admission is not SetupCompletionOutcome.OK:
                raise AppException(SetupErrorCode.CLAIM_REJECTED, _SAFE_REJECTION_MESSAGE)

        hashed_password = await self._password_service.create_secure_password_hash(plain_password)

        async with self._uow:
            outcome = await self._uow.setup_completion.complete(
                expected_generation=request.claim_generation,
                token_digest=token_digest,
                user_id=uuid.uuid4(),
                admin_username=normalized_username,
                admin_email=request.admin_email,
                admin_password_hash=hashed_password,
            )
            await self._uow.commit()
            if outcome is not SetupCompletionOutcome.OK:
                raise AppException(SetupErrorCode.CLAIM_REJECTED, _SAFE_REJECTION_MESSAGE)

        return CompleteSetupUseCaseResponse(admin_username=normalized_username)


__all__ = [
    "CompleteSetupUseCase",
    "CompleteSetupUseCaseRequest",
    "CompleteSetupUseCaseResponse",
]

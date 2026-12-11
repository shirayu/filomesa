from datetime import UTC, datetime

from pydantic import EmailStr

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class UpdateUserUseCaseRequest(UseCaseRequest):
    user_id: UserId
    actor_user_id: UserId | None = None
    username: str | None = None
    email: EmailStr | None = None
    password: str | None = None
    role: UserRole | None = None
    is_active: bool | None = None
    expires_at: datetime | None = None
    expires_at_provided: bool = False


class UpdateUserUseCaseResponse(UseCaseResponse):
    user: User


class UpdateUserUseCase(BaseUseCase[UpdateUserUseCaseRequest, UpdateUserUseCaseResponse]):
    """Use case for updating users.

    Handles the complete business workflow for updating a user:
    1. Validates user existence
    2. Validates username uniqueness (if being changed)
    3. Validates email uniqueness (if being changed)
    4. Updates user fields selectively
    5. Hashes new password if provided
    6. Saves updated user to database
    7. Returns updated user information
    """

    def __init__(self, unit_of_work: UnitOfWorkInterface, password_service: PasswordDomainService):
        """Initialize with the transaction owner and password service."""
        self._uow = unit_of_work
        self._password_service = password_service

    async def execute(self, request: UpdateUserUseCaseRequest) -> UpdateUserUseCaseResponse:
        """Execute the update user use case.

        Args:
            request: The update user request

        Returns:
            The update user response with updated user information

        Raises:
            AppException: If user not found
            AppException: If username/email conflicts occur
        """
        async with self._uow:
            if request.actor_user_id is None:
                raise AppException(AuthErrorCode.USER_ID_MISSING)
            if request.actor_user_id == request.user_id and (
                (request.role is not None and request.role != UserRole.ADMIN) or request.is_active is False
            ):
                raise AppException(
                    AuthErrorCode.ADMIN_SELF_OPERATION_FORBIDDEN,
                    "Administrators cannot demote or deactivate themselves",
                )

            user_domain_service = UserDomainService(self._uow.user, self._password_service, self._uow.local_credential)
            try:
                updated_user = await user_domain_service.update_user(
                    user_id=request.user_id,
                    username=request.username,
                    email=request.email,
                    password=request.password,
                    role=request.role,
                    is_active=request.is_active,
                    expires_at=request.expires_at,
                    expires_at_provided=request.expires_at_provided,
                )
                if request.password is not None:
                    revoked_at = datetime.now(UTC)
                    await self._uow.auth_session_user_revoker.revoke_all_for_user(request.user_id, revoked_at)
                    await self._uow.refresh_session_user_revoker.revoke_all_for_user(request.user_id, revoked_at)
                    await self._uow.api_key_user_revoker.deactivate_all_for_user(request.user_id)
                await self._uow.commit()
                return UpdateUserUseCaseResponse(user=updated_user)
            except ValueError as e:
                error_message = str(e)
                if "not found" in error_message.lower():
                    raise AppException(ServerErrorCode.NOT_FOUND, error_message) from e
                elif "username" in error_message.lower() and "already exists" in error_message.lower():
                    raise AppException(ValidationErrorCode.USER_ALREADY_EXISTS, error_message) from e
                elif "email" in error_message.lower() and "already exists" in error_message.lower():
                    raise AppException(ValidationErrorCode.EMAIL_ALREADY_EXISTS, error_message) from e
                else:
                    raise AppException(ValidationErrorCode.FIELD_INVALID, error_message) from e

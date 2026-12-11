from filomesa.domain.errors.codes import AuthErrorCode, ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.user_authorization import UserAuthorizationDomainService
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class DeleteUserUseCaseRequest(UseCaseRequest):
    user_id: UserId
    actor_user_id: UserId | None = None
    require_active_admin: bool = False
    cleanup_storage: bool = True


class DeleteUserUseCaseResponse(UseCaseResponse):
    success: bool


class DeleteUserUseCase(BaseUseCase[DeleteUserUseCaseRequest, DeleteUserUseCaseResponse]):
    """Use case for deleting users.

    Handles the complete business workflow for deleting a user:
    1. Attempts to delete user from database
    2. Validates deletion success
    3. Returns deletion result
    """

    def __init__(
        self,
        uow: UnitOfWorkInterface,
        password_service: PasswordDomainService,
        storage: MediaStorageInterface | None,
    ):
        """Initialize with required services and storage."""
        self._uow = uow
        self._password_service = password_service
        self._storage = storage

    async def execute(self, request: DeleteUserUseCaseRequest) -> DeleteUserUseCaseResponse:
        """Execute the delete user use case.

        Args:
            request: The delete user request

        Returns:
            The delete user response with success status

        Raises:
            AppException: If user not found
        """
        async with self._uow:
            if request.actor_user_id is None:
                raise AppException(AuthErrorCode.USER_ID_MISSING)
            if request.actor_user_id == request.user_id:
                raise AppException(
                    AuthErrorCode.ADMIN_SELF_OPERATION_FORBIDDEN,
                    "Administrators cannot delete themselves",
                )

            user_domain_service = UserDomainService(
                user_repository=self._uow.user,
                password_service=self._password_service,
                local_credential_repository=self._uow.local_credential,
            )
            if request.require_active_admin:
                await UserAuthorizationDomainService(self._uow.user).require_active_admin(request.actor_user_id)
            try:
                # Execute domain service
                success = await user_domain_service.delete_user(user_id=request.user_id)

                if not success:
                    raise AppException(
                        ServerErrorCode.NOT_FOUND,
                        "User not found",
                    )

                await self._uow.commit()

                if request.cleanup_storage:
                    if self._storage is None:
                        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "media storage not initialized")
                    await self._storage.delete_prefix(MediaKeyBuilder.user_prefix(user_id=request.user_id))

                # Return success response
                return DeleteUserUseCaseResponse(success=True)
            except ValueError as e:
                # Convert domain errors to appropriate domain exceptions
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    str(e),
                ) from e

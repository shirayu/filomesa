from datetime import datetime

from pydantic import EmailStr

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.browser_check_user_domain_service import BROWSER_CHECK_USERNAME_PREFIX
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class CreateUserUseCaseRequest(UseCaseRequest):
    username: str
    email: EmailStr | None
    password: str
    role: UserRole
    expires_at: datetime | None = None


class CreateUserUseCaseResponse(UseCaseResponse):
    user: User


class CreateUserUseCase(BaseUseCase[CreateUserUseCaseRequest, CreateUserUseCaseResponse]):
    """Use case for creating users.

    Handles the complete business workflow for creating a new user:
    1. Validates username uniqueness
    2. Validates email uniqueness (if provided)
    3. Hashes the password securely
    4. Creates user record in database
    5. Returns the created user information

    Transaction management:
    - Uses UnitOfWork pattern to ensure all operations are atomic
    - All database operations commit together or rollback on failure
    """

    def __init__(self, unit_of_work: UnitOfWorkInterface, password_service: PasswordDomainService):
        """Initialize with Unit of Work for transaction management."""
        self._uow = unit_of_work
        self._password_service = password_service

    async def execute(self, request: CreateUserUseCaseRequest) -> CreateUserUseCaseResponse:
        """Execute the create user use case.

        Args:
            request: The create user request

        Returns:
            The create user response with the new user information

        Raises:
            AppException: If username or email already exists
            AppException: If password validation fails
        """
        async with self._uow:
            if request.username.strip().lower().startswith(BROWSER_CHECK_USERNAME_PREFIX):
                raise AppException(
                    ValidationErrorCode.FIELD_INVALID,
                    "The browser-check username prefix is reserved for the dedicated producer",
                )
            # Create user domain service with UnitOfWork's user repository
            user_domain_service = UserDomainService(self._uow.user, self._password_service, self._uow.local_credential)

            # Execute domain service
            user = await user_domain_service.create_user(
                username=request.username,
                email=request.email,
                password=request.password,
                role=request.role,
                expires_at=request.expires_at,
            )

            # Commit all operations atomically
            await self._uow.commit()

            # Return use case response
            return CreateUserUseCaseResponse(user=user)

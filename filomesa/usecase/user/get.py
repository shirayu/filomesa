from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetUserUseCaseRequest(UseCaseRequest):
    user_id: UserId


class GetUserUseCaseResponse(UseCaseResponse):
    user: User


class GetUserUseCase(BaseUseCase[GetUserUseCaseRequest, GetUserUseCaseResponse]):
    """Use case for getting user details.

    Handles the complete business workflow for retrieving a specific user:
    1. Retrieves user from database by ID
    2. Validates user existence
    3. Returns user information
    """

    def __init__(self, user_domain_service: UserDomainService):
        """Initialize with required services."""
        self._user_domain_service = user_domain_service

    async def execute(self, request: GetUserUseCaseRequest) -> GetUserUseCaseResponse:
        """Execute the get user use case.

        Args:
            request: The get user request

        Returns:
            The get user response with user information

        Raises:
            AppException: If user is not found
        """
        # Retrieve user by ID
        user = await self._user_domain_service.get_user_by_id(request.user_id)
        if not user:
            raise AppException(
                ServerErrorCode.NOT_FOUND,
                "User not found",
            )

        # Return use case response
        return GetUserUseCaseResponse(user=user)

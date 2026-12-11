from pydantic import Field

from filomesa.domain.constants import UserSettings
from filomesa.domain.entities.user import User
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class UserInfoResponse(UseCaseResponse):
    """Response for user information."""

    user: User


class ListUsersUseCaseRequest(UseCaseRequest):
    page: int = Field(ge=0)
    limit: int = Field(ge=1, le=UserSettings.MAX_USERS_PER_PAGE)


class ListUsersUseCaseResponse(UseCaseResponse):
    users: list[User]
    total: int
    page: int
    limit: int
    total_pages: int


class ListUsersUseCase(BaseUseCase[ListUsersUseCaseRequest, ListUsersUseCaseResponse]):
    """Use case for listing users.

    Handles the complete business workflow for retrieving paginated user list:
    1. Calculates offset based on page and limit
    2. Retrieves users from database with pagination
    3. Counts total users for pagination metadata
    4. Constructs response with user data and pagination info
    """

    def __init__(self, user_domain_service: UserDomainService):
        """Initialize with required services."""
        self._user_domain_service = user_domain_service

    async def execute(self, request: ListUsersUseCaseRequest) -> ListUsersUseCaseResponse:
        """Execute the list users use case.

        Args:
            request: The list users request

        Returns:
            The list users response with paginated user data
        """
        # Calculate offset for pagination
        offset = request.page * request.limit

        # Retrieve users and total count
        users = await self._user_domain_service.list_users(offset=offset, limit=request.limit)
        total = await self._user_domain_service.count_users()

        # Calculate total pages
        total_pages = (total + request.limit - 1) // request.limit

        # Return use case response
        return ListUsersUseCaseResponse(
            users=users,
            total=total,
            page=request.page,
            limit=request.limit,
            total_pages=total_pages,
        )

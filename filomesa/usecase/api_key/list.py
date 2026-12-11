from pydantic import BaseModel, ConfigDict

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class ListApiKeyItem(BaseModel):
    """Container for API key entities paired with creator usernames."""

    model_config = ConfigDict(arbitrary_types_allowed=True, use_enum_values=True)

    api_key: ApiKey
    created_by_username: str | None = None


class ListApiKeysUseCaseRequest(UseCaseRequest):
    user_id: UserId | None = None
    """If provided, filter by specific user. If None, get all API keys (admin only)."""
    user_role: UserRole | None = None
    """User role for admin access validation (only needed when user_id is None)."""
    offset: int = 0
    """Number of API keys to skip."""
    limit: int = PaginationSettings.DEFAULT_LIMIT
    """Maximum number of API keys to return."""


class ListApiKeysUseCaseResponse(UseCaseResponse):
    items: list[ListApiKeyItem]


class ListApiKeysUseCase(BaseUseCase[ListApiKeysUseCaseRequest, ListApiKeysUseCaseResponse]):
    """Use case for listing API keys.

    Handles the complete business workflow for listing API keys:
    1. Retrieves API keys from database with user information
    2. Filters by user if specified (for regular users)
    3. Returns all API keys if no user specified (for admin users)
    4. Returns formatted API key information list
    """

    def __init__(self, api_key_domain_service: ApiKeyDomainService):
        """Initialize with required services."""
        self._api_key_domain_service = api_key_domain_service

    async def execute(self, request: ListApiKeysUseCaseRequest) -> ListApiKeysUseCaseResponse:
        """Execute the list API keys use case.

        Args:
            request: The list API keys request

        Returns:
            The list of API keys with user information

        Raises:
            AppException: If user validation fails
        """
        # Check admin access for listing all API keys
        if request.user_id is None and request.user_role != UserRole.ADMIN:
            raise AppException(AuthErrorCode.API_KEY_SCOPE_INVALID, "Admin access required")

        # Get API keys from domain service
        if request.user_id is None:
            # Admin - get all keys
            api_keys_with_usernames = await self._api_key_domain_service.get_all_api_keys_with_usernames(
                request.offset,
                request.limit,
            )
        else:
            # User - get keys for specific user
            api_keys_with_usernames = await self._api_key_domain_service.get_api_keys_by_user_with_usernames(
                request.user_id,
                request.offset,
                request.limit,
            )

        items = [
            ListApiKeyItem(api_key=api_key, created_by_username=username)
            for api_key, username in api_keys_with_usernames
        ]

        # Return use case response
        return ListApiKeysUseCaseResponse(items=items)

from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetApiKeyScopesUseCaseRequest(UseCaseRequest):
    pass  # No parameters needed for getting scopes


class GetApiKeyScopesUseCaseResponse(UseCaseResponse):
    scopes: list[UserRole]


class GetApiKeyScopesUseCase(BaseUseCase[GetApiKeyScopesUseCaseRequest, GetApiKeyScopesUseCaseResponse]):
    """Use case for getting available API key scopes.

    Handles the business workflow for retrieving available API key scopes:
    1. Returns all available UserRole values that can be used as API key scopes
    2. No authentication or validation required (public information)
    """

    async def execute(self, request: GetApiKeyScopesUseCaseRequest) -> GetApiKeyScopesUseCaseResponse:
        """Return all available UserRole values as API key scopes."""
        # Get all available user roles that can be used as API key scopes
        scopes = list(UserRole)

        # Return use case response
        return GetApiKeyScopesUseCaseResponse(scopes=scopes)

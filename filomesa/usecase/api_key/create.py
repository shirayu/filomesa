from datetime import datetime

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.api_key import PlainApiKey
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class CreateApiKeyUseCaseRequest(UseCaseRequest):
    user_id: UserId | None
    user_role: UserRole  # Add user role for permission checking
    name: str
    scope: UserRole
    expires_at: datetime | None = None


class CreateApiKeyUseCaseResponse(UseCaseResponse):
    api_key: PlainApiKey
    api_key_entity: ApiKey


class CreateApiKeyUseCase(BaseUseCase[CreateApiKeyUseCaseRequest, CreateApiKeyUseCaseResponse]):
    """Use case for creating API keys.

    Handles the complete business workflow for creating a new API key:
    1. Validates user permissions and input data
    2. Checks user API key limits
    3. Generates secure API key
    4. Creates API key record in database
    5. Returns the created API key (shown only once)
    """

    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        encryption_service: EncryptionDomainService,
    ):
        """Initialize with UnitOfWork for transaction management."""
        self._uow = unit_of_work
        self._encryption_service = encryption_service

    async def execute(self, request: CreateApiKeyUseCaseRequest) -> CreateApiKeyUseCaseResponse:
        """Execute the create API key use case.

        Args:
            request: The create API key request

        Returns:
            The create API key response with the new API key

        Raises:
            AppException: If user validation fails or limits are exceeded
        """
        # Validate user ID
        if request.user_id is None:
            raise AppException(AuthErrorCode.USER_ID_MISSING, "User ID is required")

        # Check scope permissions
        if request.scope == UserRole.ADMIN and request.user_role != UserRole.ADMIN:
            raise AppException(
                AuthErrorCode.API_KEY_SCOPE_INVALID, "Insufficient privileges to create admin-scoped API key"
            )

        async with self._uow:
            api_key_domain_service = ApiKeyDomainService(
                self._uow.api_key,
                self._uow.user,
                self._encryption_service,
            )
            try:
                plain_key, api_key_entity = await api_key_domain_service.create_api_key(
                    name=request.name,
                    scope=request.scope,
                    created_by=request.user_id,
                    expires_at=request.expires_at,
                )
            except ValueError as e:
                raise AppException(AuthErrorCode.API_KEY_NAME_REQUIRED, str(e)) from e

            await self._uow.commit()

            return CreateApiKeyUseCaseResponse(
                api_key=plain_key,
                api_key_entity=api_key_entity,
            )

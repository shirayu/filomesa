from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class DeactivateApiKeyUseCaseRequest(UseCaseRequest):
    api_key_id: ApiKeyId
    user_id: UserId


class DeactivateApiKeyUseCaseResponse(UseCaseResponse):
    success: bool
    message: str
    deactivated_key_id: ApiKeyId


class DeactivateApiKeyUseCase(BaseUseCase[DeactivateApiKeyUseCaseRequest, DeactivateApiKeyUseCaseResponse]):
    """Use case for deactivating API keys.

    Handles the complete business workflow for deactivating an API key:
    1. Validates user ownership of the API key
    2. Deactivates the API key in the database
    3. Returns success status and confirmation message
    """

    def __init__(
        self,
        unit_of_work: UnitOfWorkInterface,
        encryption_service: EncryptionDomainService,
    ):
        """Initialize with UnitOfWork for transaction management."""
        self._uow = unit_of_work
        self._encryption_service = encryption_service

    async def execute(self, request: DeactivateApiKeyUseCaseRequest) -> DeactivateApiKeyUseCaseResponse:
        """Deactivate API key with ownership validation.

        Raises:
            AppException: If user validation fails or API key not found
        """
        # Validate user ID
        user_id = self._require_user_id(request.user_id)

        async with self._uow:
            api_key_domain_service = ApiKeyDomainService(
                self._uow.api_key,
                self._uow.user,
                self._encryption_service,
            )
            success = await api_key_domain_service.deactivate_api_key(
                api_key_id=request.api_key_id,
                user_id=user_id,
            )

            if not success:
                raise AppException(
                    AuthErrorCode.API_KEY_NOT_FOUND,
                    "API key not found or access denied",
                )

            await self._uow.commit()

        return DeactivateApiKeyUseCaseResponse(
            success=True,
            message="API key deactivated successfully",
            deactivated_key_id=request.api_key_id,
        )

    def _require_user_id(self, user_id: UserId | None) -> UserId:
        if user_id is None:
            raise AppException(AuthErrorCode.USER_ID_MISSING, "User ID is required")
        return user_id

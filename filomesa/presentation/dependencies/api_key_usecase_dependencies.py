from fastapi import Depends, Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.presentation.dependencies.domain_service_dependencies import (
    get_api_key_domain_service,
    get_encryption_domain_service,
)
from filomesa.presentation.dependencies.infrastructure_dependencies import get_unit_of_work
from filomesa.usecase.api_key import (
    CreateApiKeyUseCase,
    DeactivateApiKeyUseCase,
    GetApiKeyScopesUseCase,
    ListApiKeysUseCase,
)


async def get_create_api_key_usecase(
    request: Request,
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
    encryption_domain_service: EncryptionDomainService = Depends(get_encryption_domain_service),
) -> CreateApiKeyUseCase:
    """Dependency provider for CreateApiKeyUseCase."""
    return CreateApiKeyUseCase(unit_of_work, encryption_domain_service)


async def get_list_api_keys_usecase(
    api_key_domain_service: ApiKeyDomainService = Depends(get_api_key_domain_service),
) -> ListApiKeysUseCase:
    """Dependency provider for ListApiKeysUseCase."""
    return ListApiKeysUseCase(api_key_domain_service)


async def get_deactivate_api_key_usecase(
    request: Request,
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
    encryption_domain_service: EncryptionDomainService = Depends(get_encryption_domain_service),
) -> DeactivateApiKeyUseCase:
    """Dependency provider for DeactivateApiKeyUseCase."""
    return DeactivateApiKeyUseCase(unit_of_work, encryption_domain_service)


async def get_get_api_key_scopes_usecase() -> GetApiKeyScopesUseCase:
    """Dependency provider for GetApiKeyScopesUseCase."""
    return GetApiKeyScopesUseCase()

"""API key management use cases."""
# lint: compat-export-ok - usecase package API; presentation layer imports multiple use cases per feature at once

from filomesa.usecase.api_key.create import (
    CreateApiKeyUseCase,
    CreateApiKeyUseCaseRequest,
    CreateApiKeyUseCaseResponse,
)
from filomesa.usecase.api_key.deactivate import (
    DeactivateApiKeyUseCase,
    DeactivateApiKeyUseCaseRequest,
    DeactivateApiKeyUseCaseResponse,
)
from filomesa.usecase.api_key.get_scopes import (
    GetApiKeyScopesUseCase,
    GetApiKeyScopesUseCaseRequest,
    GetApiKeyScopesUseCaseResponse,
)
from filomesa.usecase.api_key.list import (
    ListApiKeyItem,
    ListApiKeysUseCase,
    ListApiKeysUseCaseRequest,
    ListApiKeysUseCaseResponse,
)

__all__ = [
    "CreateApiKeyUseCase",
    "CreateApiKeyUseCaseRequest",
    "CreateApiKeyUseCaseResponse",
    "ListApiKeyItem",
    "ListApiKeysUseCase",
    "ListApiKeysUseCaseRequest",
    "ListApiKeysUseCaseResponse",
    "DeactivateApiKeyUseCase",
    "DeactivateApiKeyUseCaseRequest",
    "DeactivateApiKeyUseCaseResponse",
    "GetApiKeyScopesUseCase",
    "GetApiKeyScopesUseCaseRequest",
    "GetApiKeyScopesUseCaseResponse",
]

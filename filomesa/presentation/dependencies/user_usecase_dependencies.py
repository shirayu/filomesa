from fastapi import Depends, Request

from filomesa.domain.repositories.local_credential_repository import LocalCredentialMutationInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.services.user_domain_service import UserDomainService
from filomesa.presentation.dependencies.domain_service_dependencies import get_password_domain_service
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_public_runtime_write_unit_of_work,
    get_unit_of_work,
    get_user_repository,
)
from filomesa.presentation.dependencies.local_credential_dependencies import get_local_credential_repository
from filomesa.presentation.dependencies.media_dependencies import get_storage_service
from filomesa.usecase.user import (
    ChangePasswordUseCase,
    CreateUserUseCase,
    DeleteUserUseCase,
    GetUserUseCase,
    ListUsersUseCase,
    UpdateProfileUseCase,
    UpdateUserUseCase,
)


async def get_user_domain_service(
    request: Request,  # noqa: ARG001 - required for manual DI overrides
    user_repository: UserRepositoryInterface = Depends(get_user_repository),
    password_domain_service: PasswordDomainService = Depends(get_password_domain_service),
    local_credentials: LocalCredentialMutationInterface = Depends(get_local_credential_repository),
) -> UserDomainService:
    """Dependency provider for UserDomainService."""
    return UserDomainService(user_repository, password_domain_service, local_credentials)


async def get_create_user_usecase(
    request: Request,  # noqa: ARG001 - required for manual DI overrides
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
    password_domain_service: PasswordDomainService = Depends(get_password_domain_service),
) -> CreateUserUseCase:
    """Dependency provider for CreateUserUseCase."""
    return CreateUserUseCase(unit_of_work, password_domain_service)


async def get_list_users_usecase(
    user_domain_service: UserDomainService = Depends(get_user_domain_service),
) -> ListUsersUseCase:
    """Dependency provider for ListUsersUseCase."""
    return ListUsersUseCase(user_domain_service)


async def get_get_user_usecase(
    user_domain_service: UserDomainService = Depends(get_user_domain_service),
) -> GetUserUseCase:
    """Dependency provider for GetUserUseCase."""
    return GetUserUseCase(user_domain_service)


async def get_update_user_usecase(
    request: Request,  # noqa: ARG001 - required for manual DI overrides
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
    password_domain_service: PasswordDomainService = Depends(get_password_domain_service),
) -> UpdateUserUseCase:
    """Dependency provider for UpdateUserUseCase."""
    return UpdateUserUseCase(unit_of_work, password_domain_service)


async def get_update_profile_usecase(
    request: Request,  # noqa: ARG001 - required for manual DI overrides
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
    password_domain_service: PasswordDomainService = Depends(get_password_domain_service),
) -> UpdateProfileUseCase:
    """Dependency provider for UpdateProfileUseCase."""
    return UpdateProfileUseCase(unit_of_work, password_domain_service)


async def get_change_password_usecase(
    request: Request,  # noqa: ARG001 - required for manual DI overrides
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
    password_domain_service: PasswordDomainService = Depends(get_password_domain_service),
) -> ChangePasswordUseCase:
    """Dependency provider for ChangePasswordUseCase."""
    return ChangePasswordUseCase(unit_of_work, password_domain_service)


async def get_delete_user_usecase(
    unit_of_work: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    password_service: PasswordDomainService = Depends(get_password_domain_service),
    storage: MediaStorageInterface = Depends(get_storage_service),
) -> DeleteUserUseCase:
    """Dependency provider for DeleteUserUseCase."""
    return DeleteUserUseCase(unit_of_work, password_service, storage)

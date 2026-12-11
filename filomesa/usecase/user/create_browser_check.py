"""Create an execution-scoped browser-check user."""

from datetime import timedelta

from filomesa.domain.entities.user import User
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.browser_check_user_domain_service import BrowserCheckUserDomainService
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

BROWSER_CHECK_USER_TTL = timedelta(hours=24)


class CreateBrowserCheckUserUseCaseRequest(UseCaseRequest):
    """Input for the internal browser-check producer."""

    username: str
    password: str
    role: UserRole


class CreateBrowserCheckUserUseCaseResponse(UseCaseResponse):
    """Created browser-check user."""

    user: User


class CreateBrowserCheckUserUseCase(
    BaseUseCase[CreateBrowserCheckUserUseCaseRequest, CreateBrowserCheckUserUseCaseResponse]
):
    """Create a reserved user using the database server clock."""

    def __init__(self, *, uow: UnitOfWorkInterface, password_service: PasswordDomainService) -> None:
        self._uow = uow
        self._password_service = password_service

    async def execute(self, request: CreateBrowserCheckUserUseCaseRequest) -> CreateBrowserCheckUserUseCaseResponse:
        async with self._uow:
            db_now = await self._uow.database_clock.get_now()
            user = await BrowserCheckUserDomainService(
                self._uow.user, self._password_service, self._uow.local_credential
            ).create_user(
                username=request.username,
                password=request.password,
                role=request.role,
                expires_at=db_now + BROWSER_CHECK_USER_TTL,
            )
            await self._uow.commit()
        return CreateBrowserCheckUserUseCaseResponse(user=user)

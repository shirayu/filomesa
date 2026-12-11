from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.value_objects.identifiers import UserId


class UserAuthorizationDomainService:
    """Apply authorization rules that require locked user state."""

    def __init__(self, user_repository: UserRepositoryInterface):
        self._repository = user_repository

    async def require_active_admin(self, user_id: UserId) -> None:
        """Require an active administrator while holding the admin-set lock."""
        active_admins = await self._repository.get_active_admins_for_update()
        if user_id not in {admin.id for admin in active_admins}:
            raise AppException(
                AuthErrorCode.USER_NOT_FOUND,
                "An active administrator is required for cleanup",
            )

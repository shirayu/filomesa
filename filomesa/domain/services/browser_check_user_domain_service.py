"""Domain service for creating execution-scoped browser-check users."""

from datetime import UTC, datetime

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.local_credential_repository import LocalCredentialCreateInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.user_role import UserRole

BROWSER_CHECK_USERNAME_PREFIX = "browser-check-"


class BrowserCheckUserDomainService:
    """Create users in the reserved namespace with a mandatory expiry."""

    def __init__(
        self,
        user_repository: UserRepositoryInterface,
        password_service: PasswordDomainService,
        local_credentials: LocalCredentialCreateInterface,
    ) -> None:
        self._repository = user_repository
        self._password_service = password_service
        self._local_credentials = local_credentials

    async def create_user(self, *, username: str, password: str, role: UserRole, expires_at: datetime) -> User:
        normalized_username = User.normalize_username(username)
        if not normalized_username.startswith(BROWSER_CHECK_USERNAME_PREFIX):
            raise AppException(ValidationErrorCode.FIELD_INVALID, "browser-check username prefix is required")
        try:
            User.validate_password_strength(password)
        except ValueError as exc:
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc)) from exc
        if await self._repository.get_user_by_username(normalized_username):
            raise AppException(ValidationErrorCode.USER_ALREADY_EXISTS)
        hashed_password = await self._password_service.create_secure_password_hash(password)
        user = await self._repository.create_user(
            username=normalized_username,
            email=None,
            role=role,
            expires_at=expires_at,
        )
        if user.id is None:
            raise AppException(AuthErrorCode.USER_ID_MISSING)
        await self._local_credentials.create(user.id, hashed_password, datetime.now(UTC))
        return user

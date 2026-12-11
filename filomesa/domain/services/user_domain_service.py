from datetime import UTC, datetime

from pydantic import EmailStr

from filomesa.domain.constants import UserSettings
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.local_credential_repository import LocalCredentialMutationInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.user_role import UserRole


class UserDomainService:
    def __init__(
        self,
        user_repository: UserRepositoryInterface,
        password_service: PasswordDomainService,
        local_credential_repository: LocalCredentialMutationInterface,
    ):
        """Initialize with repository and password service."""
        self._repository = user_repository
        self._password_service = password_service
        self._local_credentials = local_credential_repository

    async def create_user(
        self,
        username: str,
        email: EmailStr | None,
        password: str,
        role: UserRole = UserRole.USER,
        expires_at: datetime | None = None,
    ) -> User:
        """Validate and persist a user with a local credential."""
        try:
            normalized_username = User.normalize_username(username)
        except AppException as exc:
            raise AppException(ValidationErrorCode.FIELD_INVALID, exc.message) from exc

        try:
            User.validate_password_strength(password)
        except ValueError as exc:
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc)) from exc

        # Check username uniqueness
        existing_user = await self._repository.get_user_by_username(normalized_username)
        if existing_user:
            raise AppException(ValidationErrorCode.USER_ALREADY_EXISTS)

        # Check email uniqueness if provided
        if email:
            existing_email = await self._repository.get_user_by_email(email)
            if existing_email:
                raise AppException(ValidationErrorCode.EMAIL_ALREADY_EXISTS)

        # Hash password with domain service
        hashed_password = await self._password_service.create_secure_password_hash(password)

        # Create user entity
        user = User(
            username=normalized_username,
            email=email,
            role=role,
            expires_at=expires_at,
        )

        # Persist to repository
        created_user = await self._repository.create_user(
            username=user.username,
            email=user.email,
            role=user.role,
            expires_at=expires_at,
        )
        if created_user.id is None:
            raise AppException(AuthErrorCode.USER_ID_MISSING)
        await self._local_credentials.create(created_user.id, hashed_password, datetime.now(UTC))

        return created_user

    async def get_user_by_id(self, user_id: UserId) -> User | None:
        """Return a user by ID when it exists."""
        return await self._repository.get_user_by_id(user_id)

    async def get_user_by_username(self, username: str) -> User | None:
        """Return a user by username when it exists."""
        if not username or not username.strip():
            return None
        return await self._repository.get_user_by_username(username.strip())

    async def get_user_by_email(self, email: EmailStr) -> User | None:
        """Return a user by email when it exists."""
        return await self._repository.get_user_by_email(email)

    async def update_user(
        self,
        user_id: UserId,
        username: str | None = None,
        email: EmailStr | None = None,
        password: str | None = None,
        role: UserRole | None = None,
        is_active: bool | None = None,
        expires_at: datetime | None = None,
        expires_at_provided: bool = False,
    ) -> User:
        """Update user with business rules validation.

        Args:
            user_id: ID of the user to update
            username: New username (optional)
            email: New email (optional)
            password: New password (optional)
            role: New role (optional)
            is_active: New active status (optional)
            expires_at: New account expiration time when explicitly provided

        Returns:
            Updated user entity

        Raises:
            AppException: If business rules are violated or user not found
        """
        active_admins: list[User] | None = None
        if self.requires_active_admin_guard(role=role, is_active=is_active):
            active_admins = await self._repository.get_active_admins_for_update()

        # Guarded mutations lock the active-admin set before the target row.
        user = await (
            self._repository.get_user_by_id_for_update(user_id)
            if active_admins is not None
            else self._repository.get_user_by_id(user_id)
        )
        if not user:
            raise AppException(ValidationErrorCode.FIELD_INVALID, "User not found")

        if active_admins is not None:
            self._ensure_active_admin_survives(user, active_admins)

        await self._apply_username_update(user, username)
        await self._apply_email_update(user, email)
        self._apply_role_update(user, role)
        self._apply_status_update(user, is_active)
        self._apply_expires_at_update(user, expires_at, expires_at_provided)
        hashed_password = await self._prepare_password_update(password)
        updated_user = await self._repository.update_user(user)
        if password is not None:
            assert hashed_password is not None
            if updated_user.id is None:
                raise AppException(AuthErrorCode.USER_ID_MISSING)
            await self._local_credentials.replace_password(updated_user.id, hashed_password, datetime.now(UTC))
        return updated_user

    async def delete_user(self, user_id: UserId) -> bool:
        """Delete user.

        Args:
            user_id: ID of the user to delete

        Returns:
            True if deletion successful, False otherwise
        """
        active_admins = await self._repository.get_active_admins_for_update()
        user = await self._repository.get_user_by_id_for_update(user_id)
        if user is None:
            return False

        self._ensure_active_admin_survives(user, active_admins)
        return await self._repository.delete_user(user_id)

    @staticmethod
    def requires_active_admin_guard(*, role: UserRole | None, is_active: bool | None) -> bool:
        """Return whether an update can remove the target from active admins."""
        return (role is not None and role is not UserRole.ADMIN) or is_active is False

    @staticmethod
    def _ensure_active_admin_survives(user: User, active_admins: list[User]) -> None:
        """Reject removal of the last active administrator."""
        if user.id not in {admin.id for admin in active_admins}:
            return
        if len(active_admins) == 1:
            raise AppException(
                ValidationErrorCode.LAST_ACTIVE_ADMIN_PROTECTED,
                "At least one active administrator must remain",
            )

    async def list_users(self, offset: int, limit: int) -> list[User]:
        """List users with pagination.

        Args:
            offset: Number of users to skip
            limit: Maximum number of users to return

        Returns:
            List of user entities
        """
        # Use settings constants for pagination validation
        if offset < 0:
            offset = 0
        if limit <= 0 or limit > UserSettings.MAX_USERS_PER_PAGE:
            limit = UserSettings.DEFAULT_USERS_PER_PAGE

        return await self._repository.list_users(offset, limit)

    async def count_users(self) -> int:
        """Count total number of users.

        Returns:
            Total user count
        """
        return await self._repository.count_users()

    async def authenticate_user(self, username: str, password: str) -> User | None:
        """Authenticate user with username/password.

        Args:
            username: Username to authenticate
            password: Plain text password

        Returns:
            User entity if authentication successful, None otherwise
        """
        if not username or not password:
            return None

        # Get user by username
        user = await self.get_user_by_username(username)
        if not user or not user.is_active:
            return None

        # Note: Password verification requires hashed password from repository
        # This would need to be implemented with a separate method or
        # by extending the repository interface
        return user

    async def _apply_username_update(self, user: User, username: str | None) -> None:
        if username is None:
            return

        try:
            validated_username = User.validate_username(username)
        except ValueError as exc:
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc)) from exc

        if validated_username == user.username:
            return

        existing_user = await self._repository.get_user_by_username(validated_username)
        if existing_user:
            raise AppException(ValidationErrorCode.USER_ALREADY_EXISTS)

        user.username = validated_username

    async def _apply_email_update(self, user: User, email: EmailStr | None) -> None:
        if email is None:
            return

        if email and email != user.email:
            existing_email = await self._repository.get_user_by_email(email)
            if existing_email:
                raise AppException(ValidationErrorCode.EMAIL_ALREADY_EXISTS)

        user.email = email

    def _apply_role_update(self, user: User, role: UserRole | None) -> None:
        if role is None:
            return
        user.role = role

    def _apply_status_update(self, user: User, is_active: bool | None) -> None:
        if is_active is None:
            return
        user.is_active = is_active

    @staticmethod
    def _apply_expires_at_update(user: User, expires_at: datetime | None, expires_at_provided: bool) -> None:
        if expires_at_provided:
            user.expires_at = expires_at

    async def _prepare_password_update(self, password: str | None) -> str | None:
        if password is None:
            return None
        try:
            User.validate_password_strength(password)
        except ValueError as exc:
            raise AppException(ValidationErrorCode.FIELD_INVALID, str(exc)) from exc

        return await self._password_service.create_secure_password_hash(password)

from datetime import datetime
from typing import cast

from pydantic import EmailStr
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import asc, func, select

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.entities.user import User as DomainUser
from filomesa.domain.repositories.user_by_id_query import UserByIdQueryRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import ApiKey as ApiKeyModel
from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.repositories.chat_session_helpers import delete_user_sessions_and_history


class UserRepository(
    UserRepositoryInterface,
    UserByIdQueryRepositoryInterface,
):
    """Repository for user-related database operations."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_user(
        self,
        username: str,
        email: EmailStr | None,
        role: UserRole = UserRole.USER,
        expires_at: datetime | None = None,
    ) -> DomainUser:
        """Create a new user and return domain entity."""
        user = UserModel(
            username=username,
            email=email,
            role=role,
            expires_at=expires_at,
        )
        self.session.add(user)
        await self.session.flush()
        await self.session.refresh(user)
        return self.convert_to_domain_user(user)

    async def list_expired_browser_check_users_for_update(self, *, now: datetime, limit: int) -> list[DomainUser]:
        """Lock only expired, reserved browser-check users for cleanup."""
        expires_at = cast(ColumnElement[datetime], UserModel.expires_at)
        result = await self.session.execute(
            select(UserModel)
            .where(
                UserModel.username.startswith("browser-check-"),
                expires_at.is_not(None),
                expires_at <= now,
            )
            .order_by(cast(ColumnElement[object], UserModel.expires_at), cast(ColumnElement[object], UserModel.id))
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return [self.convert_to_domain_user(user) for user in result.scalars().all()]

    async def get_user_by_id(self, user_id: UserId) -> DomainUser | None:
        """Get user by ID."""
        user = await self._get_user_model_by_id(user_id)
        if user is None:
            return None
        return self.convert_to_domain_user(user)

    async def get_user_by_id_for_update(self, user_id: UserId) -> DomainUser | None:
        """Get user by ID and lock the row for the active transaction."""
        user = await self._get_user_model_by_id(user_id, for_update=True)
        if user is None:
            return None
        return self.convert_to_domain_user(user)

    async def get_active_admins_for_update(self) -> list[DomainUser]:
        """Get and lock the canonical active-admin set in deterministic ID order."""
        result = await self.session.execute(
            select(UserModel)
            .where(UserModel.role == UserRole.ADMIN, UserModel.is_active)
            .order_by(cast(ColumnElement[object], UserModel.id))
            .with_for_update()
        )
        return [self.convert_to_domain_user(user) for user in result.scalars().all()]

    async def get_user_by_username(self, username: str) -> DomainUser | None:
        """Get user by username."""
        user = await self._get_user_model_by_username(username)
        if user is None:
            return None
        return self.convert_to_domain_user(user)

    async def get_user_by_email(self, email: EmailStr) -> DomainUser | None:
        """Get user by email."""
        result = await self.session.execute(select(UserModel).where(UserModel.email == email))
        user = result.scalars().first()
        if user is None:
            return None
        return self.convert_to_domain_user(user)

    async def update_user(self, user: DomainUser) -> DomainUser:
        """Update user profile and authorization fields."""
        if user.id is None:
            raise ValueError("User ID cannot be None for update operation")

        existing_user = await self._get_user_model_by_id(user.id)
        if existing_user is None:
            raise ValueError("User not found")

        existing_user.username = user.username
        existing_user.email = user.email
        existing_user.role = user.role
        existing_user.is_active = user.is_active
        existing_user.token_version = user.token_version
        existing_user.expires_at = user.expires_at

        self.session.add(existing_user)
        await self.session.flush()
        await self.session.refresh(existing_user)
        return self.convert_to_domain_user(existing_user)

    async def delete_user(self, user_id: UserId) -> bool:
        """Delete user by ID."""
        user = await self._get_user_model_by_id(user_id)
        if user is None:
            return False

        await delete_user_sessions_and_history(self.session, user_id)
        await self.session.delete(user)
        await self.session.flush()
        return True

    async def list_users(self, offset: int, limit: int) -> list[DomainUser]:
        """List users with pagination."""
        result = await self.session.execute(
            select(UserModel).offset(offset).limit(limit).order_by(asc(UserModel.created_at))
        )
        users = list(result.scalars().all())
        return [self.convert_to_domain_user(user) for user in users]

    async def count_users(self) -> int:
        """Count total number of users."""
        result = await self.session.execute(select(func.count()).select_from(UserModel))
        count = result.scalar()
        return int(count or 0)

    async def _get_user_model_by_id(self, user_id: UserId, *, for_update: bool = False) -> UserModel | None:
        """Fetch infrastructure user model by ID."""
        stmt = select(UserModel).where(UserModel.id == user_id)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def _get_user_model_by_username(self, username: str) -> UserModel | None:
        """Fetch infrastructure user model by username."""
        result = await self.session.execute(select(UserModel).where(UserModel.username == username))
        return result.scalars().first()

    async def add_user_api_key(
        self,
        user_id: UserId,
        name: str,
        hashed_key: HashedApiKey,
        scope: UserRole,
        expires_at: datetime | None = None,
    ) -> DomainApiKey:
        """Add an API key to a user (aggregate root operation)."""
        # Verify user exists
        user = await self._get_user_model_by_id(user_id)
        if user is None:
            raise ValueError(f"User with ID {user_id} not found")

        # Create API key through the aggregate root
        api_key = ApiKeyModel(
            created_by=user_id,
            name=name,
            key_hash=hashed_key,
            scope=scope,
            expires_at=expires_at,
        )
        self.session.add(api_key)
        await self.session.flush()
        await self.session.refresh(api_key)
        return self._convert_to_domain_api_key(api_key)

    async def remove_user_api_key(self, user_id: UserId, api_key_id: ApiKeyId) -> bool:
        """Remove an API key from a user (aggregate root operation)."""
        # Verify user exists
        user = await self._get_user_model_by_id(user_id)
        if user is None:
            return False

        # Get API key and verify ownership
        api_key = await self._get_api_key_model_by_id(api_key_id)
        if api_key is None or api_key.created_by != user_id:
            return False

        # Delete through the aggregate root
        await self.session.delete(api_key)
        await self.session.flush()
        return True

    async def _get_api_key_model_by_id(self, api_key_id: ApiKeyId) -> ApiKeyModel | None:
        """Fetch infrastructure API key model by ID."""
        stmt = select(ApiKeyModel).where(ApiKeyModel.id == api_key_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    def convert_to_domain_user(self, user: UserModel) -> DomainUser:
        """Convert infrastructure model to domain entity."""
        return DomainUser(
            id=user.id,
            username=user.username,
            email=user.email,
            role=user.role,
            is_active=user.is_active,
            token_version=user.token_version,
            created_at=user.created_at,
            expires_at=user.expires_at,
        )

    def _convert_to_domain_api_key(self, api_key: ApiKeyModel) -> DomainApiKey:
        """Convert infrastructure API key model to domain entity."""
        return DomainApiKey(
            id=api_key.id,
            name=api_key.name,
            scope=api_key.scope,
            hashed_key=HashedApiKey.validate(api_key.key_hash) if api_key.key_hash else None,
            is_active=api_key.is_active,
            last_used_at=api_key.last_used_at,
            expires_at=api_key.expires_at,
            created_at=api_key.created_at,
            created_by=api_key.created_by,
        )

from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import and_, desc, func, select, update

from filomesa.domain.entities.api_key import ApiKey as DomainApiKey
from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.value_objects.api_key import HashedApiKey
from filomesa.domain.value_objects.identifiers import ApiKeyId, UserId
from filomesa.infrastructure.database.models import ApiKey as ApiKeyModel
from filomesa.infrastructure.database.models import User as UserModel


class ApiKeyRepository(ApiKeyRepositoryInterface):
    """Repository for API key database operations aligned with domain interface."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_api_key_by_id(self, api_key_id: ApiKeyId) -> DomainApiKey | None:
        """Get API key by its ID."""
        api_key = await self._get_api_key_model_by_id(api_key_id)
        if api_key is None:
            return None
        return self._convert_to_domain_entity(api_key)

    async def get_api_key_by_owner(self, user_id: UserId, api_key_id: ApiKeyId) -> DomainApiKey | None:
        """Get API key by its ID scoped to its creator."""
        api_key = await self._get_api_key_model_by_id_and_owner(user_id, api_key_id)
        if api_key is None:
            return None
        return self._convert_to_domain_entity(api_key)

    async def get_api_key_by_hash(self, hashed_key: HashedApiKey) -> DomainApiKey | None:
        """Get API key by its hash."""
        stmt = select(ApiKeyModel).where(
            and_(
                ApiKeyModel.key_hash == hashed_key,
                ApiKeyModel.is_active,
            )
        )
        result = await self.db.execute(stmt)
        api_key = result.scalar_one_or_none()
        if api_key is None:
            return None
        return self._convert_to_domain_entity(api_key)

    async def list_api_keys_by_user(self, user_id: UserId, offset: int, limit: int) -> list[DomainApiKey]:
        """List API keys created by a specific user."""
        api_keys_with_users = await self._get_api_keys_with_users(user_id, offset, limit)
        return [self._convert_to_domain_entity(api_key) for api_key, _ in api_keys_with_users]

    async def list_all_api_keys(self, offset: int, limit: int) -> list[DomainApiKey]:
        """List all API keys (admin only)."""
        api_keys_with_users = await self._get_api_keys_with_users(None, offset, limit)
        return [self._convert_to_domain_entity(api_key) for api_key, _ in api_keys_with_users]

    async def update_api_key(self, api_key: DomainApiKey) -> DomainApiKey:
        """Update API key information."""
        if api_key.id is None:
            raise ValueError("API key ID cannot be None for update operation")

        existing_key = await self._get_api_key_model_by_id(api_key.id)
        if existing_key is None:
            raise ValueError("API key not found")

        existing_key.name = api_key.name
        existing_key.scope = api_key.scope
        existing_key.is_active = api_key.is_active
        existing_key.expires_at = api_key.expires_at

        self.db.add(existing_key)
        await self.db.flush()
        await self.db.refresh(existing_key)
        return self._convert_to_domain_entity(existing_key)

    async def deactivate_api_key(self, api_key_id: ApiKeyId) -> bool:
        """Deactivate an API key (soft delete)."""
        api_key = await self._get_api_key_model_by_id(api_key_id)
        if api_key is None:
            return False

        api_key.is_active = False
        await self.db.flush()
        return True

    async def deactivate_api_key_by_owner(self, user_id: UserId, api_key_id: ApiKeyId) -> bool:
        """Deactivate an API key scoped to its creator."""
        api_key = await self._get_api_key_model_by_id_and_owner(user_id, api_key_id)
        if api_key is None:
            return False

        api_key.is_active = False
        await self.db.flush()
        return True

    async def deactivate_all_for_user(self, user_id: UserId) -> None:
        """Deactivate every active API key created by the user."""
        stmt = (
            update(ApiKeyModel)
            .where(
                cast("ColumnElement[bool]", ApiKeyModel.created_by == user_id),
                cast("Any", ApiKeyModel.is_active).is_(True),
            )
            .values(is_active=False)
        )
        await self.db.execute(stmt)

    async def count_api_keys_by_user(self, user_id: UserId) -> int:
        """Count active API keys for a user."""
        stmt = (
            select(func.count())
            .select_from(ApiKeyModel)
            .where(
                and_(
                    ApiKeyModel.created_by == user_id,
                    ApiKeyModel.is_active,
                )
            )
        )
        result = await self.db.execute(stmt)
        count = result.scalar()
        return int(count or 0)

    async def update_last_used(self, api_key_id: ApiKeyId) -> bool:
        """Update the last used timestamp for an API key."""
        api_key = await self._get_api_key_model_by_id(api_key_id)
        if api_key is None:
            return False

        api_key.last_used_at = datetime.now(UTC)
        await self.db.flush()
        return True

    async def list_api_keys_by_user_with_usernames(
        self, user_id: UserId, offset: int, limit: int
    ) -> list[tuple[DomainApiKey, str | None]]:
        """List API keys created by a specific user with creator usernames."""
        api_keys_with_users = await self._get_api_keys_with_users(user_id, offset, limit)
        return [
            (self._convert_to_domain_entity(api_key), user.username if user else None)
            for api_key, user in api_keys_with_users
        ]

    async def list_all_api_keys_with_usernames(self, offset: int, limit: int) -> list[tuple[DomainApiKey, str | None]]:
        """List all API keys (admin only) with creator usernames."""
        api_keys_with_users = await self._get_api_keys_with_users(None, offset, limit)
        return [
            (self._convert_to_domain_entity(api_key), user.username if user else None)
            for api_key, user in api_keys_with_users
        ]

    async def _get_api_keys_with_users(
        self, created_by: UserId | None, offset: int, limit: int
    ) -> list[tuple[ApiKeyModel, UserModel | None]]:
        """Internal helper to fetch API keys with optional creator information."""
        join_condition = cast("ColumnElement[bool]", ApiKeyModel.created_by == UserModel.id)

        stmt = (
            select(ApiKeyModel, UserModel)
            .select_from(ApiKeyModel)
            .outerjoin(UserModel, join_condition)
            .order_by(desc(ApiKeyModel.created_at))
            .offset(offset)
            .limit(limit)
        )

        if created_by is not None:
            stmt = stmt.where(ApiKeyModel.created_by == created_by)

        result = await self.db.execute(stmt)
        rows = result.all()
        return [(row[0], row[1]) for row in rows]

    async def _get_api_key_model_by_id(self, api_key_id: ApiKeyId) -> ApiKeyModel | None:
        """Fetch infrastructure API key model by ID."""
        stmt = select(ApiKeyModel).where(ApiKeyModel.id == api_key_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def _get_api_key_model_by_id_and_owner(self, user_id: UserId, api_key_id: ApiKeyId) -> ApiKeyModel | None:
        """Fetch infrastructure API key model by ID and creator."""
        stmt = select(ApiKeyModel).where(
            ApiKeyModel.id == api_key_id,
            ApiKeyModel.created_by == user_id,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    def _convert_to_domain_entity(self, api_key: ApiKeyModel) -> DomainApiKey:
        """Convert infrastructure model to domain entity."""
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

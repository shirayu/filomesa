"""Real-database coverage for API key count predicates."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import ApiKey, User
from filomesa.infrastructure.database.repositories.api_key import ApiKeyRepository


@pytest.mark.asyncio
@pytest.mark.integration
async def test_count_api_keys_by_user_counts_only_active_keys_owned_by_user(
    db_session: AsyncSession,
) -> None:
    """Exclude inactive keys and keys created by another user."""
    owner_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    db_session.add_all(
        [
            User(
                id=owner_id,
                username="api-key-count-owner",
                email="api-key-count-owner@example.com",
                role=UserRole.USER,
            ),
            User(
                id=other_user_id,
                username="api-key-count-other-user",
                email="api-key-count-other-user@example.com",
                role=UserRole.USER,
            ),
        ]
    )
    await db_session.flush()
    db_session.add_all(
        [
            ApiKey(
                created_by=owner_id,
                name="active-owned-key",
                key_hash="active-owned-key-hash",
                scope=UserRole.USER,
                is_active=True,
            ),
            ApiKey(
                created_by=owner_id,
                name="inactive-owned-key",
                key_hash="inactive-owned-key-hash",
                scope=UserRole.USER,
                is_active=False,
            ),
            ApiKey(
                created_by=other_user_id,
                name="active-other-user-key",
                key_hash="active-other-user-key-hash",
                scope=UserRole.USER,
                is_active=True,
            ),
        ]
    )
    await db_session.flush()

    repository = ApiKeyRepository(db_session)

    assert await repository.count_api_keys_by_user(owner_id) == 1

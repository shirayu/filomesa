"""Integration tests for API key write use cases.

Verifies that API key create/deactivate flows are actually committed to the database.
"""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.services.encryption_service import EncryptionDomainService
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.services.encryption_service_impl import EncryptionServiceImpl
from filomesa.usecase.api_key.create import CreateApiKeyUseCase, CreateApiKeyUseCaseRequest
from filomesa.usecase.api_key.deactivate import DeactivateApiKeyUseCase, DeactivateApiKeyUseCaseRequest


@pytest.fixture
def encryption_domain_service() -> EncryptionDomainService:
    """Real encryption domain service for API key generation."""
    return EncryptionDomainService(EncryptionServiceImpl())


@pytest.mark.asyncio
async def test_create_api_key_persists_to_database(
    db_session: AsyncSession,
    encryption_domain_service: EncryptionDomainService,
) -> None:
    """CreateApiKeyUseCase should commit the new key so it is visible in a later query."""
    user_id = uuid.uuid4()

    db_session.add(
        User(
            id=user_id,
            username="api-key-user",
            email="api-key-user@example.com",
            role=UserRole.USER,
            is_active=True,
        )
    )
    await db_session.commit()

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)
    usecase = CreateApiKeyUseCase(uow, encryption_domain_service)

    result = await usecase.execute(
        CreateApiKeyUseCaseRequest(
            user_id=user_id,
            user_role=UserRole.USER,
            name="Persisted API Key",
            scope=UserRole.USER,
        )
    )
    assert result.api_key_entity.id is not None

    async with uow:
        saved = await uow.api_key.get_api_key_by_id(result.api_key_entity.id)
        assert saved is not None
        assert saved.name == "Persisted API Key"
        assert saved.created_by == user_id


@pytest.mark.asyncio
async def test_deactivate_api_key_persists_to_database(
    db_session: AsyncSession,
    encryption_domain_service: EncryptionDomainService,
) -> None:
    """DeactivateApiKeyUseCase should commit the inactive state so it persists."""
    user_id = uuid.uuid4()

    db_session.add(
        User(
            id=user_id,
            username="deactivate-user",
            email="deactivate-user@example.com",
            role=UserRole.USER,
            is_active=True,
        )
    )
    await db_session.commit()

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)
    create_usecase = CreateApiKeyUseCase(uow, encryption_domain_service)
    created = await create_usecase.execute(
        CreateApiKeyUseCaseRequest(
            user_id=user_id,
            user_role=UserRole.USER,
            name="To Be Revoked",
            scope=UserRole.USER,
        )
    )
    assert created.api_key_entity.id is not None

    deactivate_usecase = DeactivateApiKeyUseCase(uow, encryption_domain_service)
    await deactivate_usecase.execute(
        DeactivateApiKeyUseCaseRequest(
            api_key_id=created.api_key_entity.id,
            user_id=user_id,
        )
    )

    async with uow:
        saved = await uow.api_key.get_api_key_by_id(created.api_key_entity.id)
        assert saved is not None
        assert saved.is_active is False


@pytest.mark.asyncio
async def test_api_key_repository_owner_scoped_deactivate_rejects_other_owner(
    db_session: AsyncSession,
    encryption_domain_service: EncryptionDomainService,
) -> None:
    """Owner-scoped API key repository methods must reject another user's key."""
    owner_id = uuid.uuid4()
    other_id = uuid.uuid4()

    db_session.add_all(
        [
            User(
                id=owner_id,
                username="api-key-owner",
                email="api-key-owner@example.com",
                role=UserRole.USER,
                is_active=True,
            ),
            User(
                id=other_id,
                username="api-key-other",
                email="api-key-other@example.com",
                role=UserRole.USER,
                is_active=True,
            ),
        ]
    )
    await db_session.commit()

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)
    create_usecase = CreateApiKeyUseCase(uow, encryption_domain_service)
    created = await create_usecase.execute(
        CreateApiKeyUseCaseRequest(
            user_id=owner_id,
            user_role=UserRole.USER,
            name="Owned API Key",
            scope=UserRole.USER,
        )
    )
    assert created.api_key_entity.id is not None

    async with uow:
        assert await uow.api_key.get_api_key_by_owner(other_id, created.api_key_entity.id) is None
        assert await uow.api_key.deactivate_api_key_by_owner(other_id, created.api_key_entity.id) is False
        saved = await uow.api_key.get_api_key_by_id(created.api_key_entity.id)
        assert saved is not None
        assert saved.is_active is True

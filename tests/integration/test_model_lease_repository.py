"""PostgreSQL persistence tests for the backend model lease contract."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.infrastructure.database.durable_runtime_models import ModelLeaseModel
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.repositories.model_lease import ModelLeaseRepositoryImpl
from tests.integration.model_lease_support import create_committed_user


@pytest.mark.asyncio
async def test_model_lease_repository_preserves_retry_identity_and_owner_scope(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    assert db_user.id is not None
    user_id = db_user.id
    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/model")
    owner = uuid.uuid4()
    command = uuid.uuid4()

    first = await repository.acquire(
        user_id=user_id,
        owner_id=owner,
        model_identifier=model,
        command_id=command,
    )
    retried = await repository.acquire(
        user_id=user_id,
        owner_id=owner,
        model_identifier=model,
        command_id=command,
    )
    same_owner_new_command = await repository.acquire(
        user_id=user_id,
        owner_id=owner,
        model_identifier=model,
        command_id=uuid.uuid4(),
    )
    other_owner = await repository.acquire(
        user_id=user_id,
        owner_id=uuid.uuid4(),
        model_identifier=model,
        command_id=uuid.uuid4(),
    )

    assert retried == first
    assert same_owner_new_command == first
    assert other_owner.lease_id != first.lease_id
    assert len(await repository.list_active(user_id=user_id)) == 2


@pytest.mark.asyncio
async def test_model_lease_repository_rejects_expiry_boundary_and_stale_commands(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    assert db_user.id is not None
    user_id = db_user.id
    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/model")
    owner = uuid.uuid4()
    first = await repository.acquire(
        user_id=user_id,
        owner_id=owner,
        model_identifier=model,
        command_id=uuid.uuid4(),
    )
    persisted = await db_session.get(ModelLeaseModel, first.lease_id)
    assert persisted is not None
    persisted.expires_at = await repository.get_db_now()
    await db_session.flush()

    replacement = await repository.acquire(
        user_id=user_id,
        owner_id=owner,
        model_identifier=model,
        command_id=uuid.uuid4(),
    )

    assert replacement.lease_id != first.lease_id
    assert (
        await repository.renew(
            lease_id=first.lease_id,
            user_id=user_id,
            owner_id=owner,
            model_identifier=model,
        )
        is None
    )
    assert (
        await repository.release(
            lease_id=first.lease_id,
            user_id=user_id,
            owner_id=owner,
            model_identifier=model,
        )
        is False
    )
    assert (
        await repository.release(
            lease_id=replacement.lease_id,
            user_id=user_id,
            owner_id=owner,
            model_identifier=model,
        )
        is True
    )
    assert await repository.list_active(user_id=user_id) == []


@pytest.mark.asyncio
async def test_model_lease_repository_renews_active_lease_expiry(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """Renew / matching lease and db_now < expires_at."""
    assert db_user.id is not None
    user_id = db_user.id
    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/model")
    owner = uuid.uuid4()
    lease = await repository.acquire(
        user_id=user_id,
        owner_id=owner,
        model_identifier=model,
        command_id=uuid.uuid4(),
    )

    renewed = await repository.renew(
        lease_id=lease.lease_id,
        user_id=user_id,
        owner_id=owner,
        model_identifier=model,
    )

    assert renewed is not None
    assert renewed.lease_id == lease.lease_id
    assert renewed.expires_at > lease.expires_at
    await db_session.commit()
    assert await repository.get_by_lease_id(lease.lease_id) == renewed


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "rejected_predicate",
    ["user", "owner", "model", "expiry"],
)
async def test_model_lease_repository_renew_rejects_predicate_mismatch_without_extending_expiry(
    db_session: AsyncSession,
    db_user: User,
    rejected_predicate: str,
) -> None:
    assert db_user.id is not None
    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/renew-predicate")
    owner_id = uuid.uuid4()
    lease = await repository.acquire(
        user_id=db_user.id,
        owner_id=owner_id,
        model_identifier=model,
        command_id=uuid.uuid4(),
    )
    persisted = await db_session.get(ModelLeaseModel, lease.lease_id)
    assert persisted is not None

    user_id = db_user.id
    requested_owner_id = owner_id
    requested_model = model
    if rejected_predicate == "user":
        user_id = uuid.uuid4()
    elif rejected_predicate == "owner":
        requested_owner_id = uuid.uuid4()
    elif rejected_predicate == "model":
        requested_model = ModelIdentifier.parse("provider/other-model")
    else:
        persisted.expires_at = await repository.get_db_now()
        await db_session.flush()
    expected_expires_at = persisted.expires_at

    renewed = await repository.renew(
        lease_id=lease.lease_id,
        user_id=user_id,
        owner_id=requested_owner_id,
        model_identifier=requested_model,
    )

    assert renewed is None
    assert persisted.expires_at == expected_expires_at


@pytest.mark.asyncio
async def test_model_lease_repository_keeps_same_model_leases_separate_by_user(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    assert db_user.id is not None
    other_user = User(
        id=uuid.uuid4(),
        username="other_lease_user",
        email="other_lease_user@example.com",
        role=db_user.role,
        is_active=True,
    )
    db_session.add(other_user)
    await db_session.flush()
    assert other_user.id is not None

    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/model")
    owner = uuid.uuid4()
    first = await repository.acquire(
        user_id=db_user.id,
        owner_id=owner,
        model_identifier=model,
        command_id=uuid.uuid4(),
    )
    second = await repository.acquire(
        user_id=other_user.id,
        owner_id=owner,
        model_identifier=model,
        command_id=uuid.uuid4(),
    )

    assert second.lease_id != first.lease_id
    assert [lease.lease_id for lease in await repository.list_active(user_id=db_user.id)] == [first.lease_id]
    assert [lease.lease_id for lease in await repository.list_active(user_id=other_user.id)] == [second.lease_id]


@pytest.mark.asyncio
async def test_model_lease_survives_new_engine_connection_and_uses_database_clock(
    integration_database_url: str,
) -> None:
    user_id = await create_committed_user(integration_database_url)
    first_engine = create_async_engine(integration_database_url, echo=False)
    model = ModelIdentifier.parse("provider/reconnect")
    try:
        async with AsyncSession(bind=first_engine, expire_on_commit=False) as session:
            repository = ModelLeaseRepositoryImpl(session)
            lease = await repository.acquire(
                user_id=user_id,
                owner_id=uuid.uuid4(),
                model_identifier=model,
                command_id=uuid.uuid4(),
            )
            await session.commit()
    finally:
        await first_engine.dispose()

    second_engine = create_async_engine(integration_database_url, echo=False)
    try:
        async with AsyncSession(bind=second_engine, expire_on_commit=False) as reopened_session:
            reopened_repository = ModelLeaseRepositoryImpl(reopened_session)
            assert await reopened_repository.get_by_lease_id(lease.lease_id) == lease
            persisted = await reopened_session.get(ModelLeaseModel, lease.lease_id)
            assert persisted is not None
            persisted.expires_at = await reopened_repository.get_db_now()
            await reopened_session.commit()
    finally:
        await second_engine.dispose()

    third_engine = create_async_engine(integration_database_url, echo=False)
    try:
        async with AsyncSession(bind=third_engine, expire_on_commit=False) as recovered_session:
            recovered_repository = ModelLeaseRepositoryImpl(recovered_session)
            assert await recovered_repository.get_by_lease_id(lease.lease_id) == lease.model_copy(
                update={"expires_at": persisted.expires_at}
            )
            assert await recovered_repository.list_active(user_id=user_id) == []
    finally:
        await third_engine.dispose()


@pytest.mark.asyncio
async def test_model_lease_repository_aggregates_active_model_identifiers_across_users_and_owners(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """Scheduler aggregation must span users and owners, not just one caller."""
    assert db_user.id is not None
    other_user = User(
        id=uuid.uuid4(),
        username="scheduler_other_user",
        email="scheduler_other_user@example.com",
        role=db_user.role,
        is_active=True,
    )
    db_session.add(other_user)
    await db_session.flush()
    assert other_user.id is not None

    repository = ModelLeaseRepositoryImpl(db_session)
    shared_model = ModelIdentifier.parse("provider/shared")
    unleased_model = ModelIdentifier.parse("provider/unleased")

    await repository.acquire(
        user_id=db_user.id,
        owner_id=uuid.uuid4(),
        model_identifier=shared_model,
        command_id=uuid.uuid4(),
    )
    await repository.acquire(
        user_id=other_user.id,
        owner_id=uuid.uuid4(),
        model_identifier=shared_model,
        command_id=uuid.uuid4(),
    )

    active_models = await repository.list_active_model_identifiers()

    assert shared_model in active_models
    assert unleased_model not in active_models
    assert await repository.has_active_lease(shared_model) is True
    assert await repository.has_active_lease(unleased_model) is False


@pytest.mark.asyncio
async def test_model_lease_repository_scheduler_aggregation_excludes_expired_leases(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """The scheduler must consult DB-clock expiry, not a stale in-memory read."""
    assert db_user.id is not None
    user_id = db_user.id
    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/expiring-for-scheduler")
    lease = await repository.acquire(
        user_id=user_id,
        owner_id=uuid.uuid4(),
        model_identifier=model,
        command_id=uuid.uuid4(),
    )
    persisted = await db_session.get(ModelLeaseModel, lease.lease_id)
    assert persisted is not None
    persisted.expires_at = await repository.get_db_now()
    await db_session.flush()

    assert model not in await repository.list_active_model_identifiers()
    assert await repository.has_active_lease(model) is False

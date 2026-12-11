"""PostgreSQL persistence tests for conditional model lease release-all."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseErrorKind, ModelLeaseProviderFailureState
from filomesa.infrastructure.database.durable_runtime_models import ModelLeaseControlModel
from filomesa.infrastructure.database.model_lease_models import (
    ModelLeaseCommandModel,
    ModelLeaseModel,
    ModelLeaseProviderFailureModel,
)
from filomesa.infrastructure.database.models import User
from filomesa.infrastructure.database.repositories.model_lease import ModelLeaseRepositoryImpl


async def _persistence_snapshot(session: AsyncSession) -> tuple[tuple[object, ...], ...]:
    """Read every release-all-owned persistence surface as an independent oracle."""
    controls = await session.execute(select(ModelLeaseControlModel))
    leases = await session.execute(select(ModelLeaseModel))
    commands = await session.execute(select(ModelLeaseCommandModel))
    failures = await session.execute(select(ModelLeaseProviderFailureModel))
    return (
        tuple(
            sorted(
                (
                    row.user_id,
                    row.model_id,
                    row.control_revision,
                )
                for row in controls.scalars().all()
            )
        ),
        tuple(
            sorted(
                (
                    row.lease_id,
                    row.user_id,
                    row.model_id,
                    row.owner_id,
                    row.control_revision,
                    row.expires_at,
                )
                for row in leases.scalars().all()
            )
        ),
        tuple(
            sorted(
                (
                    row.user_id,
                    row.owner_id,
                    row.model_id,
                    row.command_id,
                    row.lease_id,
                    row.control_revision,
                    row.expires_at,
                )
                for row in commands.scalars().all()
            )
        ),
        tuple(
            sorted(
                (
                    row.model_id,
                    row.state,
                    row.updated_at,
                )
                for row in failures.scalars().all()
            )
        ),
    )


@pytest.mark.asyncio
async def test_model_lease_release_all_advances_fence_and_rejects_stale_recovery(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """Release-all is user/model scoped and fences old acquire intent atomically."""
    assert db_user.id is not None
    user_id = db_user.id
    other_user = User(
        id=uuid.uuid4(),
        username="release_all_other_user",
        email="release_all_other_user@example.com",
        role=db_user.role,
        is_active=True,
    )
    db_session.add(other_user)
    await db_session.flush()
    assert other_user.id is not None

    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/release-all")
    other_model = ModelIdentifier.parse("provider/release-all-other")
    first_command = uuid.uuid4()
    first = await repository.acquire(
        user_id=user_id,
        owner_id=uuid.uuid4(),
        model_identifier=model,
        command_id=first_command,
    )
    second = await repository.acquire(
        user_id=user_id,
        owner_id=uuid.uuid4(),
        model_identifier=model,
        command_id=uuid.uuid4(),
    )
    untouched_model_lease = await repository.acquire(
        user_id=user_id,
        owner_id=uuid.uuid4(),
        model_identifier=other_model,
        command_id=uuid.uuid4(),
    )
    other_user_lease = await repository.acquire(
        user_id=other_user.id,
        owner_id=uuid.uuid4(),
        model_identifier=model,
        command_id=uuid.uuid4(),
    )

    projection = await repository.list_projection(user_id=user_id, model_identifier=model)
    assert projection.controls[0].control_revision == 1
    assert {lease.lease_id for lease in projection.leases} == {first.lease_id, second.lease_id}
    full_projection = await repository.list_projection(user_id=user_id)
    assert {lease.lease_id for lease in full_projection.leases} == {
        first.lease_id,
        second.lease_id,
        untouched_model_lease.lease_id,
    }
    assert {control.model_id for control in full_projection.controls} == {
        model.to_wire_value(),
        other_model.to_wire_value(),
    }
    assert {lease.lease_id for lease in projection.leases} == {first.lease_id, second.lease_id}
    assert {control.model_id for control in projection.controls} == {model.to_wire_value()}

    await repository.set_failure(model_identifier=model, state=ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED)
    await repository.set_failure(model_identifier=other_model, state=ModelLeaseProviderFailureState.LOAD_FAILED)
    await db_session.flush()

    released_count, control = await repository.release_all(
        user_id=user_id,
        model_identifier=model,
        expected_control_revision=1,
    )
    assert released_count == 2
    assert control.control_revision == 2
    assert await repository.list_projection(user_id=user_id, model_identifier=model) == projection.model_copy(
        update={"leases": [], "controls": [control]}
    )
    assert await repository.get_by_lease_id(untouched_model_lease.lease_id) == untouched_model_lease
    assert await repository.get_by_lease_id(other_user_lease.lease_id) == other_user_lease

    after_success_snapshot = await _persistence_snapshot(db_session)

    with pytest.raises(AppException) as release_retry:
        await repository.release_all(
            user_id=user_id,
            model_identifier=model,
            expected_control_revision=1,
        )
    assert release_retry.value.error_code == ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT

    with pytest.raises(AppException) as stale_recovery:
        await repository.acquire(
            user_id=user_id,
            owner_id=first.owner_id,
            model_identifier=model,
            command_id=uuid.uuid4(),
            expected_control_revision=1,
        )
    assert stale_recovery.value.error_code == ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT

    with pytest.raises(AppException) as stale_command:
        await repository.acquire(
            user_id=user_id,
            owner_id=first.owner_id,
            model_identifier=model,
            command_id=first_command,
        )
    assert stale_command.value.error_code == ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT

    assert await _persistence_snapshot(db_session) == after_success_snapshot

    empty_advance_count, empty_advance_control = await repository.release_all(
        user_id=user_id,
        model_identifier=model,
        expected_control_revision=2,
    )
    assert empty_advance_count == 0
    assert empty_advance_control.control_revision == 3
    persisted_control = await db_session.get(ModelLeaseControlModel, (user_id, model.to_wire_value()))
    assert persisted_control is not None
    assert persisted_control.control_revision == 3
    after_empty_advance_snapshot = await _persistence_snapshot(db_session)

    with pytest.raises(AppException) as stale_empty_retry:
        await repository.release_all(
            user_id=user_id,
            model_identifier=model,
            expected_control_revision=2,
        )
    assert stale_empty_retry.value.error_code == ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT
    assert await _persistence_snapshot(db_session) == after_empty_advance_snapshot


@pytest.mark.asyncio
async def test_acquire_rejects_an_expected_revision_when_no_control_row_exists(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """A caller holding a revision for a control row that is gone must not silently recreate it.

    The stale-revision branch is already covered for an existing row; this pins
    the companion case where the row itself is absent.
    """
    assert db_user.id is not None
    user_id = db_user.id
    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/absent-control")

    before = await _persistence_snapshot(db_session)

    with pytest.raises(AppException) as conflict:
        await repository.acquire(
            user_id=user_id,
            owner_id=uuid.uuid4(),
            model_identifier=model,
            command_id=uuid.uuid4(),
            expected_control_revision=1,
        )

    assert conflict.value.error_code == ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT
    assert conflict.value.context["lease_error"] == ModelLeaseErrorKind.CONTROL_REVISION_CONFLICT.value
    # The refused acquire must not leave a control row or lease behind.
    assert await _persistence_snapshot(db_session) == before


@pytest.mark.asyncio
async def test_acquire_creates_the_first_control_revision_without_an_expected_revision(
    db_session: AsyncSession,
    db_user: User,
) -> None:
    """The same absent-row state is valid when the caller claims no prior revision."""
    assert db_user.id is not None
    user_id = db_user.id
    repository = ModelLeaseRepositoryImpl(db_session)
    model = ModelIdentifier.parse("provider/first-control")

    lease = await repository.acquire(
        user_id=user_id,
        owner_id=uuid.uuid4(),
        model_identifier=model,
        command_id=uuid.uuid4(),
    )

    projection = await repository.list_projection(user_id=user_id, model_identifier=model)
    assert [control.control_revision for control in projection.controls] == [1]
    assert [item.lease_id for item in projection.leases] == [lease.lease_id]

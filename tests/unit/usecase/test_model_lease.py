"""Use-case tests for model lease ownership and transaction boundaries."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    ModelLease,
    ModelLeaseCommandResult,
    ModelLeaseControl,
    ModelLeaseErrorKind,
    ModelLeaseListProjection,
)
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    ReleaseAllModelLeasesUseCase,
    ReleaseAllModelLeasesUseCaseRequest,
    ReleaseModelLeaseUseCase,
    ReleaseModelLeaseUseCaseRequest,
    RenewModelLeaseUseCase,
    RenewModelLeaseUseCaseRequest,
)


class _Lock:
    def __init__(self, events: list[str]) -> None:
        self._events = events

    async def __aenter__(self) -> _Lock:
        self._events.append("lock-enter")
        return self

    async def __aexit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        self._events.append("lock-exit")


class _Coordination:
    def __init__(self, events: list[str]) -> None:
        self._events = events

    def lock(self, model_identifier: ModelIdentifier) -> _Lock:
        self._events.append(f"lock:{model_identifier.to_wire_value()}")
        return _Lock(self._events)


class _Repository:
    def __init__(
        self,
        lease: ModelLease | None,
        events: list[str],
        release_result: bool = False,
        *,
        db_now: datetime | None = None,
        renew_succeeds: bool = True,
    ) -> None:
        self.lease = lease
        self._events = events
        self._release_result = release_result
        self._db_now = db_now or (lease.expires_at - timedelta(seconds=1) if lease is not None else datetime.now(UTC))
        self._renew_succeeds = renew_succeeds

    async def acquire(self, **kwargs: object) -> ModelLease:
        self._events.append("acquire")
        if self.lease is None:
            raise AssertionError("acquire requires a configured lease")
        return self.lease

    async def get_by_lease_id(self, lease_id: object) -> ModelLease | None:
        self._events.append("read")
        return self.lease

    async def get_acquire_command(self, **kwargs: object) -> ModelLeaseCommandResult | None:
        return None

    async def get_db_now(self) -> datetime:
        return self._db_now

    async def renew(self, **kwargs: object) -> ModelLease | None:
        self._events.append("renew")
        return self.lease if self._renew_succeeds else None

    async def release(self, **kwargs: object) -> bool:
        self._events.append("release")
        return self._release_result

    async def release_all(self, **kwargs: object) -> tuple[int, ModelLeaseControl]:
        self._events.append("release-all")
        if self.lease is None:
            raise AssertionError("release-all requires a configured lease")
        return 1, ModelLeaseControl(
            user_id=self.lease.user_id,
            model_identifier=self.lease.model_identifier,
            control_revision=2,
        )

    async def list_active(self, **kwargs: object) -> list[ModelLease]:
        return [self.lease] if self.lease is not None else []

    async def list_projection(self, **kwargs: object) -> ModelLeaseListProjection:
        return ModelLeaseListProjection(leases=await self.list_active(**kwargs), controls=[])


class _Uow:
    def __init__(self, repo: _Repository, coordination: _Coordination, events: list[str]) -> None:
        self.model_lease = repo
        self.model_lease_query = repo
        self.model_lease_acquire = repo
        self.model_lease_renew = repo
        self.model_lease_release = repo
        self.model_lease_release_all = repo
        self.model_lease_list = repo
        self.model_lease_coordination = coordination
        self._events = events

    async def __aenter__(self) -> _Uow:
        self._events.append("uow-enter")
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc_val: BaseException | None, exc_tb: object
    ) -> None:
        self._events.append("uow-exit")

    async def commit(self) -> None:
        self._events.append("commit")


def _make_lease() -> ModelLease:
    return ModelLease(
        lease_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        model_identifier=ModelIdentifier.parse("provider/model"),
        owner_id=uuid.uuid4(),
        control_revision=1,
        expires_at=datetime.now(UTC) + timedelta(minutes=1),
    )


@pytest.mark.asyncio
async def test_acquire_commits_inside_model_coordination() -> None:
    events: list[str] = []
    lease = _make_lease()
    uow = _Uow(_Repository(lease, events), _Coordination(events), events)
    request = AcquireModelLeaseUseCaseRequest(
        user_id=lease.user_id,
        model_identifier=lease.model_identifier,
        owner_id=lease.owner_id,
        command_id=uuid.uuid4(),
    )

    response = await AcquireModelLeaseUseCase(uow).execute(request)

    assert response.lease == lease
    assert events == ["uow-enter", "lock:provider/model", "lock-enter", "acquire", "commit", "lock-exit", "uow-exit"]


@pytest.mark.asyncio
async def test_renew_rejects_lease_owned_by_another_runtime() -> None:
    events: list[str] = []
    lease = _make_lease()
    uow = _Uow(_Repository(lease, events), _Coordination(events), events)
    request = RenewModelLeaseUseCaseRequest(
        user_id=lease.user_id,
        lease_id=lease.lease_id,
        model_identifier=lease.model_identifier,
        owner_id=uuid.uuid4(),
    )

    with pytest.raises(AppException) as error:
        await RenewModelLeaseUseCase(uow).execute(request)

    assert error.value.context["lease_error"] == ModelLeaseErrorKind.LEASE_NOT_OWNED.value
    assert "renew" not in events


@pytest.mark.asyncio
async def test_renew_rejects_missing_lease_without_renew_or_commit() -> None:
    events: list[str] = []
    requested_lease = _make_lease()
    uow = _Uow(_Repository(None, events), _Coordination(events), events)
    request = RenewModelLeaseUseCaseRequest(
        user_id=requested_lease.user_id,
        lease_id=requested_lease.lease_id,
        model_identifier=requested_lease.model_identifier,
        owner_id=requested_lease.owner_id,
    )

    with pytest.raises(AppException) as error:
        await RenewModelLeaseUseCase(uow).execute(request)

    assert error.value.error_code == ServerErrorCode.NOT_FOUND
    assert error.value.context == {"lease_error": ModelLeaseErrorKind.LEASE_NOT_FOUND.value}
    assert "renew" not in events
    assert "commit" not in events


@pytest.mark.asyncio
async def test_renew_rejects_expired_lease_before_command() -> None:
    events: list[str] = []
    lease = _make_lease()
    uow = _Uow(
        _Repository(lease, events, db_now=lease.expires_at),
        _Coordination(events),
        events,
    )
    request = RenewModelLeaseUseCaseRequest(
        user_id=lease.user_id,
        lease_id=lease.lease_id,
        model_identifier=lease.model_identifier,
        owner_id=lease.owner_id,
    )

    with pytest.raises(AppException) as error:
        await RenewModelLeaseUseCase(uow).execute(request)

    assert error.value.error_code == ServerErrorCode.NOT_FOUND
    assert error.value.context == {"lease_error": ModelLeaseErrorKind.LEASE_EXPIRED.value}
    assert "renew" not in events
    assert "commit" not in events


@pytest.mark.asyncio
async def test_renew_rejects_expiry_between_precheck_and_atomic_command() -> None:
    events: list[str] = []
    lease = _make_lease()
    uow = _Uow(
        _Repository(lease, events, renew_succeeds=False),
        _Coordination(events),
        events,
    )
    request = RenewModelLeaseUseCaseRequest(
        user_id=lease.user_id,
        lease_id=lease.lease_id,
        model_identifier=lease.model_identifier,
        owner_id=lease.owner_id,
    )

    with pytest.raises(AppException) as error:
        await RenewModelLeaseUseCase(uow).execute(request)

    assert error.value.error_code == ServerErrorCode.NOT_FOUND
    assert error.value.context == {"lease_error": ModelLeaseErrorKind.LEASE_EXPIRED.value}
    assert events.count("renew") == 1
    assert "commit" not in events


@pytest.mark.asyncio
async def test_release_commits_inside_model_coordination() -> None:
    """Release / matching active lease, use-case wiring."""
    events: list[str] = []
    lease = _make_lease()
    uow = _Uow(_Repository(lease, events, release_result=True), _Coordination(events), events)
    request = ReleaseModelLeaseUseCaseRequest(
        user_id=lease.user_id,
        lease_id=lease.lease_id,
        model_identifier=lease.model_identifier,
        owner_id=lease.owner_id,
    )

    response = await ReleaseModelLeaseUseCase(uow).execute(request)

    assert response.released is True
    assert events == [
        "uow-enter",
        "lock:provider/model",
        "lock-enter",
        "release",
        "commit",
        "lock-exit",
        "uow-exit",
    ]


@pytest.mark.asyncio
async def test_release_reports_no_state_change_for_stale_lease() -> None:
    """Release / stale lease, owner mismatch, or already expired."""
    events: list[str] = []
    lease = _make_lease()
    uow = _Uow(_Repository(lease, events, release_result=False), _Coordination(events), events)
    request = ReleaseModelLeaseUseCaseRequest(
        user_id=lease.user_id,
        lease_id=lease.lease_id,
        model_identifier=lease.model_identifier,
        owner_id=lease.owner_id,
    )

    response = await ReleaseModelLeaseUseCase(uow).execute(request)

    assert response.released is False
    assert "commit" in events


@pytest.mark.asyncio
async def test_release_all_commits_inside_model_coordination() -> None:
    events: list[str] = []
    lease = _make_lease()
    uow = _Uow(_Repository(lease, events), _Coordination(events), events)
    request = ReleaseAllModelLeasesUseCaseRequest(
        user_id=lease.user_id,
        model_identifier=lease.model_identifier,
        expected_control_revision=1,
    )

    response = await ReleaseAllModelLeasesUseCase(uow).execute(request)

    assert response.released_count == 1
    assert response.control.control_revision == 2
    assert events == [
        "uow-enter",
        "lock:provider/model",
        "lock-enter",
        "release-all",
        "commit",
        "lock-exit",
        "uow-exit",
    ]

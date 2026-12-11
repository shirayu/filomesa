"""Tests for expired browser-check user cleanup."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobStatus
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.media_object_key import MediaObjectPrefix
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.maintenance.user_expiration import CleanupExpiredBrowserCheckUsersJob
from filomesa.usecase.user_expiration import (
    CleanupExpiredBrowserCheckUsersUseCase,
    CleanupExpiredBrowserCheckUsersUseCaseRequest,
)
from tests.unit.presentation.conftest import DummyStorage
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class FakeStorage(DummyStorage):
    """Storage fake that records deletion order and can fail once."""

    def __init__(self, events: list[str], *, fail: bool = False) -> None:
        super().__init__()
        self.events = events
        self.fail = fail
        self.deleted_prefixes: list[MediaObjectPrefix] = []

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        self.events.append("storage")
        if self.fail:
            raise OSError("storage unavailable")
        self.deleted_prefixes.append(prefix)


def _expired_user(username: str) -> User:
    return User(
        id=uuid4(),
        username=username,
        role=UserRole.USER,
        is_active=True,
        expires_at=datetime(2026, 1, 1, 11, 59, tzinfo=UTC),
    )


@pytest.mark.asyncio
async def test_cleanup_deletes_expired_reserved_users_storage_before_database() -> None:
    events: list[str] = []
    storage = FakeStorage(events)
    users = [_expired_user("browser-check-one"), _expired_user("browser-check-two")]
    units: list[StubUnitOfWork] = []

    def uow_factory() -> StubUnitOfWork:
        uow = StubUnitOfWork()
        uow._database_clock.now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        index = len(units)
        if index < len(users):
            uow.user.add_user(users[index])
        original_delete = uow.user.delete_user

        async def delete_user(user_id: UserId) -> bool:
            events.append("database")
            return await original_delete(user_id)

        uow.user.delete_user = delete_user  # pyright: ignore[reportAttributeAccessIssue]  # test-only method spy
        units.append(uow)
        return uow

    result = await CleanupExpiredBrowserCheckUsersUseCase(
        uow_factory=uow_factory,
        storage=storage,
    ).execute(CleanupExpiredBrowserCheckUsersUseCaseRequest(batch_size=2))

    assert result.processed_count == 2
    assert result.deleted_count == 2
    assert result.error_count == 0
    assert events == ["storage", "database", "storage", "database"]
    assert len(storage.deleted_prefixes) == 2
    assert all(unit._committed for unit in units[:2])


@pytest.mark.asyncio
async def test_cleanup_keeps_row_for_retry_when_storage_delete_fails() -> None:
    events: list[str] = []
    storage = FakeStorage(events, fail=True)
    user = _expired_user("browser-check-retry")
    uow = StubUnitOfWork()
    uow._database_clock.now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    uow.user.add_user(user)

    result = await CleanupExpiredBrowserCheckUsersUseCase(
        uow_factory=lambda: uow,
        storage=storage,
    ).execute(CleanupExpiredBrowserCheckUsersUseCaseRequest(batch_size=1))

    assert result.processed_count == 0
    assert result.deleted_count == 0
    assert result.error_count == 1
    assert events == ["storage"]
    assert user.id is not None
    assert await uow.user.get_user_by_id(user.id) is user
    uow.assert_rolled_back()
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_cleanup_keeps_row_for_retry_when_database_delete_fails() -> None:
    events: list[str] = []
    storage = FakeStorage(events)
    user = _expired_user("browser-check-database-retry")
    uow = StubUnitOfWork()
    uow._database_clock.now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    uow.user.add_user(user)

    async def delete_user(_user_id: UserId) -> bool:
        events.append("database")
        return False

    uow.user.delete_user = delete_user  # pyright: ignore[reportAttributeAccessIssue]  # test-only method stub
    result = await CleanupExpiredBrowserCheckUsersUseCase(
        uow_factory=lambda: uow,
        storage=storage,
    ).execute(CleanupExpiredBrowserCheckUsersUseCaseRequest(batch_size=1))

    assert result.processed_count == 0
    assert result.deleted_count == 0
    assert result.error_count == 1
    assert events == ["storage", "database"]
    assert storage.deleted_prefixes
    assert user.id is not None
    assert await uow.user.get_user_by_id(user.id) is user
    uow.assert_rolled_back()
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_cleanup_stops_without_work_when_no_expired_user_is_available() -> None:
    uow = StubUnitOfWork()
    storage = FakeStorage([])

    result = await CleanupExpiredBrowserCheckUsersUseCase(
        uow_factory=lambda: uow,
        storage=storage,
    ).execute(CleanupExpiredBrowserCheckUsersUseCaseRequest(batch_size=1))

    assert result.processed_count == 0
    assert result.deleted_count == 0
    assert result.error_count == 0
    assert storage.deleted_prefixes == []


@pytest.mark.asyncio
async def test_cleanup_rolls_back_when_candidate_has_no_persisted_id() -> None:
    uow = StubUnitOfWork()
    candidate = User(
        username="browser-check-without-id",
        role=UserRole.USER,
        expires_at=datetime(2026, 1, 1, 11, 59, tzinfo=UTC),
    )

    async def list_candidates(*, now: datetime, limit: int) -> list[User]:
        return [candidate]

    uow.user.list_expired_browser_check_users_for_update = list_candidates  # pyright: ignore[reportAttributeAccessIssue]  # test-only method stub
    storage = FakeStorage([])

    result = await CleanupExpiredBrowserCheckUsersUseCase(
        uow_factory=lambda: uow,
        storage=storage,
    ).execute(CleanupExpiredBrowserCheckUsersUseCaseRequest(batch_size=1))

    assert result.processed_count == 0
    assert result.deleted_count == 0
    assert result.error_count == 1
    assert storage.deleted_prefixes == []
    uow.assert_rolled_back()
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_cleanup_candidate_query_excludes_nonexpired_and_fixed_users() -> None:
    uow = StubUnitOfWork()
    now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    uow._database_clock.now = now
    expired = _expired_user("browser-check-expired")
    unexpired = User(
        id=uuid4(),
        username="browser-check-live",
        expires_at=now + timedelta(minutes=1),
    )
    fixed = User(id=uuid4(), username="manual-ui-check-user", expires_at=now - timedelta(minutes=1))
    uow.user.add_user(expired)
    uow.user.add_user(unexpired)
    uow.user.add_user(fixed)

    candidates = await uow.user.list_expired_browser_check_users_for_update(now=now, limit=10)

    assert candidates == [expired]


@pytest.mark.asyncio
async def test_maintenance_job_maps_cleanup_counts() -> None:
    user = _expired_user("browser-check-job")
    uow = StubUnitOfWork()
    uow._database_clock.now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    uow.user.add_user(user)
    storage = FakeStorage([])
    job = CleanupExpiredBrowserCheckUsersJob(
        usecase_factory=lambda: CleanupExpiredBrowserCheckUsersUseCase(uow_factory=lambda: uow, storage=storage),
        execution_settings_factory=lambda: MaintenanceExecutionSettings.model_validate(
            {"cleanup_expired_browser_check_users": {"batch_size": 1}}
        ),
    )

    result = await job.run(
        MaintenanceJobContext(
            started_at=datetime(2026, 1, 1, 12, 0, tzinfo=UTC),
            maintenance_run_token="test-run",
        )
    )

    assert result.status is MaintenanceJobStatus.SUCCESS
    assert result.processed_count == 1
    assert result.summary is not None
    assert result.summary.deleted_count == 1
    assert job.name == "cleanup_expired_browser_check_users"

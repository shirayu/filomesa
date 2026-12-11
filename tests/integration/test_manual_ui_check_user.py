"""Integration coverage for concurrency-safe dev manual UI check user create/delete."""

from __future__ import annotations

import asyncio
import io
import uuid
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import SecretStr
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlmodel import select

from filomesa.domain.services.media_storage import BlobAttributes
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.durable_runtime_models import ChatSessionSettlementModel, DurableChatActionModel
from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.models import UserRole
from filomesa.infrastructure.database.workflow_models import WorkflowExecution, WorkflowExecutionStep
from filomesa.presentation.server_factory import create_app_factory
from scripts.tools.manual_ui_check_user import (
    DEV_CONTAINER_HOSTNAME,
    MANUAL_UI_CHECK_USERNAME,
    ManualUiCheckUserCredentials,
    _run,
    acquire_lock,
    create_manual_ui_check_user,
    delete_manual_ui_check_user,
    read_credentials,
    write_credentials,
)
from tests.factories import make_http_test_client
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.runtime_write_epoch_test_support import (
    CURRENT_TOKEN,
    RuntimeWriteEpochTestIds,
    prepare_epoch_database,
)
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN


async def _count_manual_ui_check_users(database_url: str) -> int:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            result = await session.execute(select(UserModel).where(UserModel.username == MANUAL_UI_CHECK_USERNAME))
            return len(result.scalars().all())
    finally:
        await engine.dispose()


async def _manual_ui_check_user_snapshot(
    database_url: str,
) -> tuple[UserId, str, str | None, UserRole, bool] | None:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            result = await session.execute(select(UserModel).where(UserModel.username == MANUAL_UI_CHECK_USERNAME))
            user = result.scalar_one_or_none()
            if user is None:
                return None
            assert user.id is not None
            return (user.id, user.username, user.email, user.role, user.is_active)
    finally:
        await engine.dispose()


async def _seed_active_admin(database_url: str) -> None:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            session.add(
                UserModel(
                    id=uuid.uuid4(),
                    username=f"seed-admin-{uuid.uuid4().hex[:8]}",
                    email=None,
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
            await session.commit()
    finally:
        await engine.dispose()


async def _seed_protected_graph_for_user(database_url: str, user_id: UserId) -> RuntimeWriteEpochTestIds:
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            _, ids = await prepare_epoch_database(
                connection,
                user_id=user_id,
                epoch_token=CURRENT_TOKEN,
            )
            return ids
    finally:
        await engine.dispose()


async def _protected_graph_exists(database_url: str, ids: RuntimeWriteEpochTestIds) -> dict[str, bool]:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            return {
                "user": (await session.get(UserModel, ids.user)) is not None,
                "chat_session": (await session.get(ChatSession, ids.session)) is not None,
                "chat_message": (await session.get(ChatMessage, ids.message)) is not None,
                "workflow_execution": (await session.get(WorkflowExecution, ids.execution)) is not None,
                "workflow_execution_step": (await session.get(WorkflowExecutionStep, (ids.execution, 0))) is not None,
                "chat_session_settlement": (await session.get(ChatSessionSettlementModel, ids.session)) is not None,
                "durable_chat_action": (await session.get(DurableChatActionModel, ids.action)) is not None,
            }
    finally:
        await engine.dispose()


@pytest.fixture(autouse=True)
def isolated_credentials_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Redirect the state directory and both state files to a per-test temp path."""
    import scripts.tools.manual_ui_check_user as manual_ui_check_user

    state_dir = tmp_path / "state"
    credentials_path = state_dir / "manual-ui-check-user.json"
    monkeypatch.setattr(manual_ui_check_user, "CREDENTIALS_PATH", credentials_path)
    monkeypatch.setattr(manual_ui_check_user, "LOCK_PATH", state_dir / "manual-ui-check-user.lock")
    monkeypatch.setattr(manual_ui_check_user, "MANUAL_UI_CHECK_STATE_DIR", state_dir)
    return credentials_path


def _database_manager(database_url: str) -> DatabaseManager:
    return DatabaseManager(database_url)


async def _create_manual_ui_check_user_with_manager(database_url: str) -> str:
    """Create the manual UI check user and close its database manager on one event loop."""
    db_manager = _database_manager(database_url)
    try:
        password = await create_manual_ui_check_user(db_manager)
        write_credentials(ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password=password))
        stored = read_credentials()
        assert stored is not None
        return stored.password
    finally:
        await db_manager.close()


def _create_in_locked_thread(database_url: str) -> str | BaseException:
    """Run create_manual_ui_check_user under the real flock, on a real OS thread.

    Runs its own event loop on a dedicated thread so the blocking flock call
    genuinely races against other threads/processes holding the same lock,
    the same way independent agent processes would.
    """
    try:
        with acquire_lock():

            async def _inner() -> str:
                db_manager = _database_manager(database_url)
                try:
                    password = await create_manual_ui_check_user(db_manager)
                    write_credentials(
                        ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password=password)
                    )
                    return password
                finally:
                    await db_manager.close()

            return asyncio.run(_inner())
    except BaseException as exc:  # noqa: BLE001 - propagated to the awaiting coroutine for assertion
        return exc


def _delete_in_locked_thread(database_url: str) -> None | BaseException:
    """Run delete_manual_ui_check_user under the real flock, on a real OS thread."""
    try:
        with acquire_lock():

            async def _inner() -> None:
                db_manager = _database_manager(database_url)
                try:
                    await delete_manual_ui_check_user(
                        db_manager,
                        storage=FakeMediaStorage(),
                        runtime_write_epoch_token=SecretStr(TEST_RUNTIME_WRITE_TOKEN),
                    )
                finally:
                    await db_manager.close()

            asyncio.run(_inner())
            return None
    except BaseException as exc:  # noqa: BLE001 - propagated to the awaiting coroutine for assertion
        return exc


@pytest.mark.asyncio
async def test_create_creates_user_and_writes_0600_credentials(isolated_database_url: str) -> None:
    db_manager = _database_manager(isolated_database_url)
    try:
        password = await create_manual_ui_check_user(db_manager)
        write_credentials(ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password=password))
    finally:
        await db_manager.close()

    assert await _count_manual_ui_check_users(isolated_database_url) == 1
    stored = read_credentials()
    assert stored is not None
    assert stored.password == password


@pytest.mark.asyncio
async def test_create_is_idempotent_and_reuses_stored_password(isolated_database_url: str) -> None:
    db_manager = _database_manager(isolated_database_url)
    try:
        first_password = await create_manual_ui_check_user(db_manager)
        write_credentials(ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password=first_password))
        second_password = await create_manual_ui_check_user(db_manager)
    finally:
        await db_manager.close()

    assert second_password == first_password
    assert await _count_manual_ui_check_users(isolated_database_url) == 1


@pytest.mark.asyncio
async def test_delete_removes_user_and_credentials(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
) -> None:
    db_manager = _database_manager(isolated_database_url)
    try:
        password = await create_manual_ui_check_user(db_manager)
        write_credentials(ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password=password))
        await _seed_active_admin(isolated_database_url)
    finally:
        await db_manager.close()

    runtime_db_manager = _database_manager(isolated_runtime_database_url)
    try:
        await delete_manual_ui_check_user(
            runtime_db_manager,
            storage=FakeMediaStorage(),
            runtime_write_epoch_token=SecretStr(TEST_RUNTIME_WRITE_TOKEN),
        )
    finally:
        await runtime_db_manager.close()

    assert await _count_manual_ui_check_users(isolated_database_url) == 0
    assert read_credentials() is None


@pytest.mark.asyncio
async def test_delete_removes_protected_graph_with_production_cli_composition(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The CLI delete path removes protected rows before deleting the manual UI check user."""
    db_manager = _database_manager(isolated_database_url)
    try:
        password = await create_manual_ui_check_user(db_manager)
        write_credentials(ManualUiCheckUserCredentials(username=MANUAL_UI_CHECK_USERNAME, password=password))
    finally:
        await db_manager.close()

    snapshot = await _manual_ui_check_user_snapshot(isolated_database_url)
    assert snapshot is not None
    user_id = snapshot[0]
    ids = await _seed_protected_graph_for_user(isolated_database_url, user_id)
    await _seed_active_admin(isolated_database_url)
    storage = FakeMediaStorage()
    media_key = MediaKeyBuilder.message(user_id, uuid.uuid4(), uuid.uuid4(), "original", "jpg")
    await storage.put(media_key, io.BytesIO(b"manual UI check user media"), "image/jpeg", attributes=BlobAttributes())

    expected_graph = {
        "user": True,
        "chat_session": True,
        "chat_message": True,
        "workflow_execution": True,
        "workflow_execution_step": True,
        "chat_session_settlement": True,
        "durable_chat_action": True,
    }
    assert await _protected_graph_exists(isolated_database_url, ids) == expected_graph
    assert storage.contains_prefix(MediaKeyBuilder.user_prefix(user_id))

    import scripts.tools.manual_ui_check_user as manual_ui_check_user

    monkeypatch.setenv("NODE_ENV", "development")
    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_DEV_COMPOSE_DB_HOST", make_url(isolated_runtime_database_url).host or "")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", CURRENT_TOKEN)
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setattr(manual_ui_check_user.socket, "gethostname", lambda: DEV_CONTAINER_HOSTNAME)
    monkeypatch.setattr(manual_ui_check_user, "_build_storage_service", lambda: storage)

    assert await _run("delete") == 0

    assert await _protected_graph_exists(isolated_database_url, ids) == dict.fromkeys(expected_graph, False)
    assert read_credentials() is None
    assert not storage.contains_prefix(MediaKeyBuilder.user_prefix(user_id))


@pytest.mark.asyncio
async def test_delete_succeeds_when_user_does_not_exist(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
) -> None:
    db_manager = _database_manager(isolated_runtime_database_url)
    try:
        await delete_manual_ui_check_user(
            db_manager,
            storage=FakeMediaStorage(),
            runtime_write_epoch_token=SecretStr(TEST_RUNTIME_WRITE_TOKEN),
        )
    finally:
        await db_manager.close()

    assert await _count_manual_ui_check_users(isolated_database_url) == 0
    assert read_credentials() is None


@pytest.mark.asyncio
async def test_db_user_only_is_not_mutated_by_create_or_delete(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
) -> None:
    """A user matching the fixed username but with no stored credentials is not this tool's to touch."""
    engine = create_async_engine(isolated_database_url)
    try:
        async with AsyncSession(engine) as session:
            session.add(
                UserModel(
                    id=uuid.uuid4(),
                    username=MANUAL_UI_CHECK_USERNAME,
                    email=None,
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()
    finally:
        await engine.dispose()

    before = await _manual_ui_check_user_snapshot(isolated_database_url)
    assert before is not None

    db_manager = _database_manager(isolated_database_url)
    try:
        with pytest.raises(Exception, match="not owned by this tool"):
            await create_manual_ui_check_user(db_manager)
    finally:
        await db_manager.close()

    runtime_db_manager = _database_manager(isolated_runtime_database_url)
    try:
        with pytest.raises(Exception, match="not owned by this tool"):
            await delete_manual_ui_check_user(
                runtime_db_manager,
                storage=FakeMediaStorage(),
                runtime_write_epoch_token=SecretStr(TEST_RUNTIME_WRITE_TOKEN),
            )
    finally:
        await runtime_db_manager.close()

    assert await _manual_ui_check_user_snapshot(isolated_database_url) == before


@pytest.mark.asyncio
async def test_concurrent_create_create_both_succeed_with_one_user(isolated_database_url: str) -> None:
    results = await asyncio.gather(
        asyncio.to_thread(_create_in_locked_thread, isolated_database_url),
        asyncio.to_thread(_create_in_locked_thread, isolated_database_url),
    )
    for result in results:
        assert not isinstance(result, BaseException), result

    assert await _count_manual_ui_check_users(isolated_database_url) == 1
    assert read_credentials() is not None


@pytest.mark.asyncio
async def test_concurrent_delete_delete_both_succeed_with_zero_users(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
) -> None:
    setup_result = await asyncio.to_thread(_create_in_locked_thread, isolated_database_url)
    assert not isinstance(setup_result, BaseException), setup_result
    await _seed_active_admin(isolated_database_url)

    results = await asyncio.gather(
        asyncio.to_thread(_delete_in_locked_thread, isolated_runtime_database_url),
        asyncio.to_thread(_delete_in_locked_thread, isolated_runtime_database_url),
    )
    for result in results:
        assert not isinstance(result, BaseException), result

    assert await _count_manual_ui_check_users(isolated_database_url) == 0
    assert read_credentials() is None


@pytest.mark.asyncio
async def test_concurrent_create_delete_leaves_consistent_state(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
) -> None:
    setup_result = await asyncio.to_thread(_create_in_locked_thread, isolated_database_url)
    assert not isinstance(setup_result, BaseException), setup_result
    await _seed_active_admin(isolated_database_url)

    results = await asyncio.gather(
        asyncio.to_thread(_create_in_locked_thread, isolated_database_url),
        asyncio.to_thread(_delete_in_locked_thread, isolated_runtime_database_url),
    )
    for result in results:
        assert not isinstance(result, BaseException), result

    user_count = await _count_manual_ui_check_users(isolated_database_url)
    credentials_present = read_credentials() is not None
    assert (user_count == 1 and credentials_present) or (user_count == 0 and not credentials_present)


def test_stored_credentials_log_in_through_the_real_auth_login_endpoint(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Credentials written by the tool must work against the real /auth/login path."""
    password = asyncio.run(_create_manual_ui_check_user_with_manager(isolated_database_url))

    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "test-runtime-write-token-000000000000000000000")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")

    app = create_app_factory()

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        login_response = client.post(
            "/auth/login",
            data={"username": MANUAL_UI_CHECK_USERNAME, "password": password},
        )
        assert login_response.status_code == 200

        me_response = client.get("/api/users/me")
        assert me_response.status_code == 200
        assert me_response.json()["username"] == MANUAL_UI_CHECK_USERNAME

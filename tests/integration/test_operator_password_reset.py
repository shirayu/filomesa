"""Real PostgreSQL acceptance coverage for the operator password reset capability.

The operator login holds no privilege on the credential and session tables; the only
path to change them is the registered SECURITY DEFINER reset function. Expected table,
role, and grant sets below are written out literally instead of derived from the
production constants under test.
"""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.repositories.operator_password_reset_repository import OperatorPasswordResetOutcome
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.current_artifacts import install_current_database_artifacts
from filomesa.infrastructure.database.migration_target_verification import current_database_target_issues
from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork, SqlAlchemyUnitOfWork
from tests.integration.conftest import DatabaseIdentityTestCredentials

_OLD_HASH = "old-hash-value"
_NEW_HASH = "new-hash-value"
_RESET_CALL = "SELECT operator_reset_user_password(:username, :password_hash)"
_CREDENTIAL_AND_SESSION_TABLES = (
    ("users", "username"),
    ("local_credentials", "user_id"),
    ("auth_sessions", "user_id"),
    ("refresh_sessions", "user_id"),
    ("api_keys", "created_by"),
)
_PROTECTED_TABLES = (
    "chat_sessions",
    "chat_messages",
    "workflow_executions",
    "workflow_execution_steps",
    "chat_session_settlements",
    "durable_chat_actions",
)


def _uow_for(url: str) -> tuple[DatabaseManager, OperatorUnitOfWork]:
    manager = DatabaseManager(url)
    return manager, OperatorUnitOfWork(lambda: AsyncSession(manager.engine))


async def _insert_user(engine: AsyncEngine, username: str, *, with_credential: bool = True) -> uuid.UUID:
    user_id = uuid.uuid4()
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO users (id, username, role, is_active, token_version, created_at) "
                "VALUES (:id, :username, CAST('USER' AS userrole), true, 0, now())"
            ),
            {"id": user_id, "username": username},
        )
        if with_credential:
            await connection.execute(
                text("INSERT INTO local_credentials (user_id, password_hash) VALUES (:id, :hash)"),
                {"id": user_id, "hash": _OLD_HASH},
            )
        await connection.execute(
            text(
                "INSERT INTO refresh_sessions (id, user_id, token_hash, token_family_id, expires_at, created_at) "
                "VALUES (gen_random_uuid(), :id, :token, gen_random_uuid(), now() + interval '1 day', now())"
            ),
            {"id": user_id, "token": f"refresh-{user_id}"},
        )
        await connection.execute(
            text(
                "INSERT INTO auth_sessions (id, user_id, token_hash, expires_at, created_at) "
                "VALUES (gen_random_uuid(), :id, :token, now() + interval '1 day', now())"
            ),
            {"id": user_id, "token": f"auth-{user_id}"},
        )
        await connection.execute(
            text(
                "INSERT INTO api_keys (id, created_by, name, key_hash, scope, is_active, created_at) "
                "VALUES (gen_random_uuid(), :id, :name, :hash, CAST('USER' AS userrole), true, now())"
            ),
            {"id": user_id, "name": f"key-{username}", "hash": f"hash-{username}"},
        )
    return user_id


async def _snapshot(engine: AsyncEngine, user_id: uuid.UUID) -> tuple[str | None, int, int, int, int]:
    """Return credential hash, active sessions, total sessions, and active API keys."""
    async with engine.connect() as connection:
        password_hash = (
            await connection.execute(
                text("SELECT password_hash FROM local_credentials WHERE user_id = :id"), {"id": user_id}
            )
        ).scalar_one_or_none()
        counts = (
            await connection.execute(
                text(
                    "SELECT "
                    "(SELECT count(*) FROM auth_sessions WHERE user_id = :id AND revoked_at IS NULL), "
                    "(SELECT count(*) FROM refresh_sessions WHERE user_id = :id AND revoked_at IS NULL), "
                    "(SELECT count(*) FROM auth_sessions WHERE user_id = :id) "
                    "+ (SELECT count(*) FROM refresh_sessions WHERE user_id = :id), "
                    "(SELECT count(*) FROM api_keys WHERE created_by = :id AND is_active)"
                ),
                {"id": user_id},
            )
        ).one()
    return password_hash, int(counts[0]), int(counts[1]), int(counts[2]), int(counts[3])


@pytest_asyncio.fixture
async def owner_engine(isolated_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_operator_reset_replaces_one_credential_and_revokes_only_that_users_sessions(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    owner_engine: AsyncEngine,
) -> None:
    target = await _insert_user(owner_engine, "reset_target")
    bystander = await _insert_user(owner_engine, "reset_bystander")
    manager, uow = _uow_for(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        async with uow:
            outcome = await uow.operator_password_reset.reset_password(username="reset_target", password_hash=_NEW_HASH)
            await uow.commit()
    finally:
        await manager.close()

    assert outcome is OperatorPasswordResetOutcome.OK
    assert await _snapshot(owner_engine, target) == (_NEW_HASH, 0, 0, 2, 0)
    assert await _snapshot(owner_engine, bystander) == (_OLD_HASH, 1, 1, 2, 1)
    async with owner_engine.connect() as connection:
        changed_at = (
            await connection.execute(
                text("SELECT password_changed_at FROM local_credentials WHERE user_id = :id"), {"id": target}
            )
        ).scalar_one()
    assert abs((datetime.now(UTC) - changed_at).total_seconds()) < 60


@pytest.mark.asyncio
async def test_operator_reset_does_not_report_success_for_missing_user_or_credential(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    owner_engine: AsyncEngine,
) -> None:
    no_credential = await _insert_user(owner_engine, "reset_no_credential", with_credential=False)
    manager, uow = _uow_for(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        async with uow:
            missing_user = await uow.operator_password_reset.reset_password(
                username="reset_nobody", password_hash=_NEW_HASH
            )
            missing_credential = await uow.operator_password_reset.reset_password(
                username="reset_no_credential", password_hash=_NEW_HASH
            )
            await uow.commit()
    finally:
        await manager.close()

    assert missing_user is OperatorPasswordResetOutcome.USER_NOT_FOUND
    assert missing_credential is OperatorPasswordResetOutcome.CREDENTIAL_NOT_FOUND
    assert await _snapshot(owner_engine, no_credential) == (None, 1, 1, 2, 1)


@pytest.mark.asyncio
async def test_operator_reset_leaves_no_partial_write_when_api_key_update_fails(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    owner_engine: AsyncEngine,
) -> None:
    target = await _insert_user(owner_engine, "reset_rollback")
    async with owner_engine.begin() as connection:
        await connection.execute(
            text(
                "CREATE FUNCTION _reject_api_key_update() RETURNS trigger LANGUAGE plpgsql "
                "AS $$ BEGIN RAISE EXCEPTION 'injected failure'; END $$"
            )
        )
        await connection.execute(
            text(
                "CREATE TRIGGER _reject_api_key_update BEFORE UPDATE ON api_keys "
                "FOR EACH ROW EXECUTE FUNCTION _reject_api_key_update()"
            )
        )
    operator_engine = create_async_engine(
        database_identity_test_credentials.operator_url(isolated_database_url), hide_parameters=True
    )
    try:
        async with operator_engine.connect() as connection:
            with pytest.raises(DBAPIError, match="injected failure"):
                await connection.execute(text(_RESET_CALL), {"username": "reset_rollback", "password_hash": _NEW_HASH})
            await connection.rollback()
    finally:
        await operator_engine.dispose()

    assert await _snapshot(owner_engine, target) == (_OLD_HASH, 1, 1, 2, 1)


@pytest.mark.asyncio
@pytest.mark.parametrize(("table", "column"), _CREDENTIAL_AND_SESSION_TABLES)
@pytest.mark.parametrize(
    "statement",
    (
        "SELECT * FROM {table}",
        "UPDATE {table} SET {column} = {column}",
        "DELETE FROM {table}",
        "INSERT INTO {table} ({column}) VALUES (NULL)",
    ),
)
async def test_operator_has_no_direct_access_to_credential_and_session_tables(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    table: str,
    column: str,
    statement: str,
) -> None:
    operator_engine = create_async_engine(
        database_identity_test_credentials.operator_url(isolated_database_url), hide_parameters=True
    )
    try:
        async with operator_engine.connect() as connection:
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text(statement.format(table=table, column=column)))
            await connection.rollback()
    finally:
        await operator_engine.dispose()


@pytest.mark.asyncio
async def test_runtime_login_cannot_execute_the_reset_function(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    owner_engine: AsyncEngine,
) -> None:
    target = await _insert_user(owner_engine, "reset_runtime_denied")
    runtime_engine = create_async_engine(
        database_identity_test_credentials.runtime_url(isolated_database_url), hide_parameters=True
    )
    try:
        async with runtime_engine.connect() as connection:
            with pytest.raises(DBAPIError, match="permission denied for function"):
                await connection.execute(
                    text(_RESET_CALL), {"username": "reset_runtime_denied", "password_hash": _NEW_HASH}
                )
            await connection.rollback()
    finally:
        await runtime_engine.dispose()

    assert await _snapshot(owner_engine, target) == (_OLD_HASH, 1, 1, 2, 1)


@pytest.mark.asyncio
async def test_non_operator_unit_of_work_cannot_reach_the_reset_capability(isolated_database_url: str) -> None:
    manager = DatabaseManager(isolated_database_url)
    try:
        uow = SqlAlchemyUnitOfWork(lambda: AsyncSession(manager.engine))
        with pytest.raises(Exception, match="operator composition root"):
            _ = uow.operator_password_reset
    finally:
        await manager.close()


@pytest.mark.asyncio
async def test_reset_stays_outside_the_runtime_epoch_fence(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    owner_engine: AsyncEngine,
) -> None:
    operator_engine = create_async_engine(
        database_identity_test_credentials.operator_url(isolated_database_url), hide_parameters=True
    )
    try:
        async with owner_engine.connect() as connection:
            body = (
                await connection.execute(
                    text("SELECT prosrc FROM pg_proc WHERE proname = 'operator_reset_user_password'")
                )
            ).scalar_one()
            trigger_tables = {
                row[0]
                for row in await connection.execute(
                    text(
                        "SELECT DISTINCT tgrelid::regclass::text FROM pg_trigger "
                        "WHERE tgname LIKE 'trg_runtime_epoch_%'"
                    )
                )
            }
        assert trigger_tables == set(_PROTECTED_TABLES)
        assert not any(table in body for table in _PROTECTED_TABLES)

        # Supplying the epoch setting through the operator session cannot open a protected write.
        async with operator_engine.connect() as connection:
            await connection.execute(text("SELECT set_config('app.runtime_write_epoch_token', 'forged', true)"))
            with pytest.raises(DBAPIError, match="permission denied"):
                await connection.execute(text("DELETE FROM chat_sessions"))
            await connection.rollback()
    finally:
        await operator_engine.dispose()


@pytest.mark.asyncio
async def test_function_contract_is_read_back_after_fresh_install_and_after_repair(
    isolated_database_url: str,
    owner_engine: AsyncEngine,
) -> None:
    async def function_state() -> tuple[bool, list[str], bool, bool, bool]:
        async with owner_engine.connect() as connection:
            row = (
                await connection.execute(
                    text(
                        "SELECT prosecdef, proconfig, "
                        "has_function_privilege('filomesa_operator', oid, 'EXECUTE'), "
                        "has_function_privilege('filomesa_runtime', oid, 'EXECUTE'), "
                        "has_function_privilege('public', oid, 'EXECUTE') "
                        "FROM pg_proc WHERE proname = 'operator_reset_user_password'"
                    )
                )
            ).one()
        return row[0], list(row[1]), row[2], row[3], row[4]

    expected = (True, ["search_path=pg_catalog, public"], True, False, False)
    assert await function_state() == expected

    async with owner_engine.begin() as connection:
        await connection.execute(text("DROP FUNCTION operator_reset_user_password(varchar, text)"))
        await connection.run_sync(install_current_database_artifacts)
        issues = await connection.run_sync(current_database_target_issues)
    assert issues == ()
    assert await function_state() == expected


@pytest.mark.asyncio
async def test_target_verification_rejects_grant_drift_on_the_reset_function(owner_engine: AsyncEngine) -> None:
    async with owner_engine.begin() as connection:
        await connection.execute(
            text("GRANT EXECUTE ON FUNCTION operator_reset_user_password(varchar, text) TO filomesa_runtime")
        )
        runtime_grant_issues = await connection.run_sync(current_database_target_issues)
        await connection.execute(
            text("REVOKE EXECUTE ON FUNCTION operator_reset_user_password(varchar, text) FROM filomesa_runtime")
        )
        await connection.execute(text("GRANT SELECT ON local_credentials TO filomesa_operator"))
        table_grant_issues = await connection.run_sync(current_database_target_issues)
    assert len(runtime_grant_issues) == 1
    assert len(table_grant_issues) == 1

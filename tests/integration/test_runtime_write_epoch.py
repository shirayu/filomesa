"""Real PostgreSQL coverage for the protected runtime-write epoch fence."""

from collections.abc import Mapping
from typing import Any

import pytest
from fastapi import FastAPI, Request
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.runtime_write_contract import (
    OPERATOR_DATABASE_ROLE,
    RUNTIME_DATABASE_ROLE,
    RUNTIME_EPOCH_SETTING,
    DatabaseRoleId,
)
from filomesa.infrastructure.database.unit_of_work import (
    OperatorUnitOfWork,
)
from filomesa.presentation.cli.db.cutover import _create_uow as create_operator_uow
from filomesa.presentation.dependencies.infrastructure_dependencies import get_public_runtime_write_unit_of_work
from filomesa.presentation.runtime_contract import RuntimeMethod
from filomesa.presentation.runtime_route_registration import PublicRuntimeWriteRegistrationProof
from tests.integration.conftest import DatabaseIdentityTestCredentials
from tests.integration.runtime_write_epoch_test_support import (
    CURRENT_TOKEN,
    WRONG_TOKEN,
    ProtectedOperation,
    attempt_operation,
    prepare_epoch_database,
    protected_operations,
)
from tests.runtime_write_ownership_fixture import (
    DatabaseIdentityExpectation,
    load_runtime_write_ownership_fixture,
)
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN, make_test_settings

OWNERSHIP_FIXTURE = load_runtime_write_ownership_fixture()


def _database_identity(database_role: str) -> DatabaseIdentityExpectation:
    matches = tuple(
        identity for identity in OWNERSHIP_FIXTURE.database_identities if identity.database_role == database_role
    )
    assert len(matches) == 1
    return matches[0]


def _runtime_app(database_url: str) -> FastAPI:
    app = FastAPI()
    app.state.db_manager = DatabaseManager(database_url)
    app.state.runtime_ready = True
    settings = make_test_settings(database_url)
    app.state.settings = settings.model_copy(
        update={
            "runtime_write": settings.runtime_write.model_copy(
                update={"epoch_token": SecretStr(CURRENT_TOKEN)},
            )
        }
    )
    return app


def _runtime_request(app: FastAPI) -> Request:
    return Request({"type": "http", "app": app})


def _public_registration() -> PublicRuntimeWriteRegistrationProof:
    return PublicRuntimeWriteRegistrationProof(
        endpoint_id=RuntimeEndpointId.SESSION_TITLE,
        method=RuntimeMethod.PATCH,
        path_template="/api/sessions/{session_id}",
    )


async def _attempt_role_statement(
    connection: AsyncConnection,
    *,
    role_name: str,
    statement: str,
    parameters: Mapping[str, Any] | None = None,
    epoch_token: str | None = None,
    operator_bypass: bool = False,
) -> bool:
    transaction = await connection.begin()
    try:
        await connection.execute(text(f"SET LOCAL ROLE {role_name}"))
        if epoch_token is not None:
            await connection.execute(
                text(f"SELECT set_config('{RUNTIME_EPOCH_SETTING}', :epoch_token, true)"),
                {"epoch_token": epoch_token},
            )
        if operator_bypass:
            await connection.execute(text("SELECT set_config('filomesa.operator_write_bypass', 'on', true)"))
        await connection.execute(text(statement), parameters or {})
    except DBAPIError:
        await transaction.rollback()
        return False
    await transaction.rollback()
    return True


@pytest.mark.asyncio
async def test_production_operator_factory_preserves_identity_to_database(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    operator_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        async with owner_engine.begin() as connection:
            _, ids = await prepare_epoch_database(connection)

        operator_uow = create_operator_uow(operator_manager)
        assert isinstance(operator_uow, OperatorUnitOfWork)
        operator_identity = _database_identity(DatabaseRoleId.OPERATOR.value)
        async with operator_uow:
            assert operator_uow.database_role_binding.session_user == (
                database_identity_test_credentials.operator_login
            )
            assert operator_uow.database_role_binding.current_user == operator_identity.role_name
            assert operator_uow.database_role_binding.database_role.value == operator_identity.database_role
            assert await operator_uow.runtime_cutover.get_cutover(ids.action) is None
    finally:
        await operator_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_production_factories_reject_reversed_and_owner_connections(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    owner_app = _runtime_app(isolated_database_url)
    operator_app = _runtime_app(database_identity_test_credentials.operator_url(isolated_database_url))
    runtime_manager = DatabaseManager(database_identity_test_credentials.runtime_url(isolated_database_url))
    try:
        for app in (owner_app, operator_app):
            uow = get_public_runtime_write_unit_of_work(_runtime_request(app), _public_registration())
            with pytest.raises(AppException, match="not authorized"):
                await uow.__aenter__()

        operator_uow = create_operator_uow(runtime_manager)
        with pytest.raises(AppException, match="not authorized"):
            await operator_uow.__aenter__()
    finally:
        await owner_app.state.db_manager.close()
        await operator_app.state.db_manager.close()
        await runtime_manager.close()


@pytest.mark.asyncio
async def test_database_login_roles_reject_cross_boundary_access(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    runtime_engine = create_async_engine(
        database_identity_test_credentials.runtime_url(isolated_database_url),
        hide_parameters=True,
    )
    operator_engine = create_async_engine(
        database_identity_test_credentials.operator_url(isolated_database_url),
        hide_parameters=True,
    )
    try:
        async with owner_engine.begin() as connection:
            await prepare_epoch_database(connection)

        async with runtime_engine.connect() as connection:
            with pytest.raises(DBAPIError):
                await connection.execute(text("SELECT id FROM runtime_write_epochs"))
            await connection.rollback()

        async with operator_engine.connect() as connection:
            with pytest.raises(DBAPIError):
                await connection.execute(text("UPDATE chat_sessions SET title = 'operator-raw-dml'"))
            await connection.rollback()
            with pytest.raises(DBAPIError):
                await connection.execute(text(f"SET ROLE {RUNTIME_DATABASE_ROLE}"))
            await connection.rollback()
    finally:
        await runtime_engine.dispose()
        await operator_engine.dispose()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_runtime_factory_rejects_wrong_dual_and_superuser_login_mutations(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    runtime_app = _runtime_app(database_identity_test_credentials.runtime_url(isolated_database_url))
    operator_app = _runtime_app(database_identity_test_credentials.operator_url(isolated_database_url))
    quoted_runtime_login = '"' + database_identity_test_credentials.runtime_login.replace('"', '""') + '"'
    try:
        async with owner_engine.begin() as connection:
            await prepare_epoch_database(connection)

        with pytest.raises(AppException, match="not authorized"):
            await get_public_runtime_write_unit_of_work(
                _runtime_request(operator_app),
                _public_registration(),
            ).__aenter__()

        async with owner_engine.begin() as connection:
            await connection.execute(text(f"GRANT {OPERATOR_DATABASE_ROLE} TO {quoted_runtime_login}"))
        with pytest.raises(AppException, match="not authorized"):
            await get_public_runtime_write_unit_of_work(
                _runtime_request(runtime_app),
                _public_registration(),
            ).__aenter__()
        async with owner_engine.begin() as connection:
            await connection.execute(text(f"REVOKE {OPERATOR_DATABASE_ROLE} FROM {quoted_runtime_login}"))
            await connection.execute(text(f"ALTER ROLE {quoted_runtime_login} SUPERUSER"))
        with pytest.raises(AppException, match="not authorized"):
            await get_public_runtime_write_unit_of_work(
                _runtime_request(runtime_app),
                _public_registration(),
            ).__aenter__()
    finally:
        async with owner_engine.begin() as connection:
            await connection.execute(text(f"ALTER ROLE {quoted_runtime_login} NOSUPERUSER"))
            await connection.execute(text(f"REVOKE {OPERATOR_DATABASE_ROLE} FROM {quoted_runtime_login}"))
        await runtime_app.state.db_manager.close()
        await operator_app.state.db_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_all_protected_operations_require_the_current_epoch(isolated_database_url: str) -> None:
    engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        async with engine.begin() as connection:
            write_epoch_id, ids = await prepare_epoch_database(connection)

        async with engine.connect() as connection:
            fixture_operations = frozenset(
                (expectation.table, expectation.operation) for expectation in OWNERSHIP_FIXTURE.protected_operations
            )
            for operation in protected_operations(write_epoch_id, ids, fixture_operations):
                identity = (operation.table, operation.operation)
                assert await attempt_operation(connection, operation, CURRENT_TOKEN), identity
                assert not await attempt_operation(connection, operation, ""), identity
                assert not await attempt_operation(connection, operation, WRONG_TOKEN), identity
                assert not await attempt_operation(connection, operation, TEST_RUNTIME_WRITE_TOKEN), identity
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_database_role_permission_receipts_match_independent_fixture(isolated_database_url: str) -> None:
    engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        async with engine.begin() as connection:
            _, ids = await prepare_epoch_database(connection)

        async with engine.connect() as connection:
            for expectation in OWNERSHIP_FIXTURE.role_matrix:
                identity = _database_identity(expectation.database_role)
                role_attributes = (
                    await connection.execute(
                        text(
                            """
                            SELECT rolcanlogin, rolreplication
                            FROM pg_roles
                            WHERE rolname = :role_name
                            """
                        ),
                        {"role_name": identity.role_name},
                    )
                ).one()
                assert bool(role_attributes[0]) is identity.login
                await connection.rollback()

                protected_statement = "UPDATE chat_sessions SET title = title WHERE id = :session_id"
                protected_parameters = {"session_id": ids.session}
                current_epoch_allowed = await _attempt_role_statement(
                    connection,
                    role_name=identity.role_name,
                    statement=protected_statement,
                    parameters=protected_parameters,
                    epoch_token=CURRENT_TOKEN,
                )
                missing_epoch_allowed = await _attempt_role_statement(
                    connection,
                    role_name=identity.role_name,
                    statement=protected_statement,
                    parameters=protected_parameters,
                )
                if current_epoch_allowed and not missing_epoch_allowed:
                    protected_dml = "epoch-only"
                elif not current_epoch_allowed and not missing_epoch_allowed:
                    protected_dml = "none"
                else:
                    protected_dml = "unfenced"

                control_reads: list[bool] = []
                control_writes: list[bool] = []
                for table in OWNERSHIP_FIXTURE.control_tables:
                    control_reads.append(
                        await _attempt_role_statement(
                            connection,
                            role_name=identity.role_name,
                            statement=f"SELECT 1 FROM {table} LIMIT 0",
                        )
                    )
                    control_writes.append(
                        await _attempt_role_statement(
                            connection,
                            role_name=identity.role_name,
                            statement=f"DELETE FROM {table} WHERE false",
                        )
                    )
                trigger_disable = await _attempt_role_statement(
                    connection,
                    role_name=identity.role_name,
                    statement="ALTER TABLE chat_sessions DISABLE TRIGGER ALL",
                )
                operator_bypass = await _attempt_role_statement(
                    connection,
                    role_name=identity.role_name,
                    statement=protected_statement,
                    parameters=protected_parameters,
                    operator_bypass=True,
                )

                assert protected_dml == expectation.protected_dml
                assert all(control_reads) is expectation.control_table_read
                assert all(control_writes) is expectation.control_table_write
                assert trigger_disable is expectation.trigger_disable
                assert bool(role_attributes[1]) is expectation.replication
                assert operator_bypass is expectation.operator_bypass
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_epoch_fence_covers_cascade_commit_and_rejected_rollback(isolated_database_url: str) -> None:
    engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        async with engine.begin() as connection:
            write_epoch_id, ids = await prepare_epoch_database(connection)
            persisted_epoch = (
                await connection.execute(
                    text(
                        """
                        SELECT id, token_digest, release_identity, release_generation
                        FROM runtime_write_epochs
                        WHERE id = :write_epoch_id
                        """
                    ),
                    {"write_epoch_id": write_epoch_id},
                )
            ).one()
            assert CURRENT_TOKEN not in repr(tuple(persisted_epoch))

        delete_session = ProtectedOperation(
            table="chat_sessions",
            operation="DELETE",
            statement="DELETE FROM chat_sessions WHERE id = :session_id",
            parameters={"session_id": ids.session},
        )
        async with engine.connect() as connection:
            assert not await attempt_operation(connection, delete_session, WRONG_TOKEN)
            assert (
                await connection.execute(
                    text("SELECT count(*) FROM chat_sessions WHERE id = :session_id"),
                    {"session_id": ids.session},
                )
            ).scalar_one() == 1

        async with engine.begin() as connection:
            await connection.execute(
                text(f"SELECT set_config('{RUNTIME_EPOCH_SETTING}', :epoch_token, true)"),
                {"epoch_token": CURRENT_TOKEN},
            )
            await connection.execute(text(delete_session.statement), delete_session.parameters)

        async with engine.connect() as connection:
            assert (
                await connection.execute(
                    text("SELECT count(*) FROM chat_sessions WHERE id = :session_id"),
                    {"session_id": ids.session},
                )
            ).scalar_one() == 0
            assert (
                await connection.execute(
                    text("SELECT count(*) FROM durable_chat_actions WHERE session_id = :session_id"),
                    {"session_id": ids.session},
                )
            ).scalar_one() == 0
            assert (
                await connection.execute(
                    text("SELECT count(*) FROM workflow_executions WHERE session_id = :session_id"),
                    {"session_id": ids.session},
                )
            ).scalar_one() == 0
    finally:
        await engine.dispose()

"""Real PostgreSQL acceptance coverage for the cutover MIGRATE SECURITY DEFINER entrypoint.

Unit tests against `StubRuntimeCutoverRepository` (see
`tests/unit/usecase/test_operate_runtime_cutover.py`) exercise the use case's
control flow with an in-memory fake. This module instead proves the real,
grant-enforced behavior installed by current database artifact provisioning:
the production operator factory can complete an end-to-end MIGRATE atomically
through `cutover_migrate_entrypoint`, while the identical operator credential
is rejected for raw protected DML, an unregistered function, and a role
switch -- these are DB-level grant facts an in-memory stub cannot prove.
"""

import argparse
import json
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.current_artifacts import (
    CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION,
)
from filomesa.infrastructure.database.runtime_write_contract import RUNTIME_DATABASE_ROLE
from filomesa.infrastructure.runtime_cutover.traffic_gateway import TrafficGatewayAdapter
from filomesa.presentation.cli.db.cutover import _create_uow as create_operator_uow
from filomesa.presentation.constants import EnvVar
from filomesa.usecase.operate_runtime_cutover import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverUseCase,
    CreateRuntimeCutoverRequest,
    CreateRuntimeCutoverUseCase,
)
from tests.integration.conftest import DatabaseIdentityTestCredentials

_NONCE = "n" * 32
_RAW_TOKEN = "cutover-entrypoint-raw-token-000000000000000"


async def _create_and_seal(
    db_manager: DatabaseManager,
    *,
    migration_identity: str,
) -> RuntimeCutoverRecord:
    uow = create_operator_uow(db_manager)
    create_request = CreateRuntimeCutoverRequest(
        environment_identity="production",
        deployment_identity="deployment-a",
        migration_identity=migration_identity,
        schema_identity="schema-a",
        release_identity="release-a",
        proof={"ticket": "change-1"},
    )
    cutover = (await CreateRuntimeCutoverUseCase(uow).execute(create_request)).cutover
    use_case = AdvanceRuntimeCutoverUseCase(create_operator_uow(db_manager), TrafficGatewayAdapter())
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
        CutoverCommand.RECORD_BACKUP,
    ):
        cutover = (
            await use_case.execute(
                AdvanceRuntimeCutoverRequest(
                    cutover_id=cutover.cutover_id,
                    command=command,
                    proof={"command": command.value},
                    backup_identity="backup-a" if command == CutoverCommand.RECORD_BACKUP else None,
                )
            )
        ).cutover
    cutover = (
        await use_case.execute(
            AdvanceRuntimeCutoverRequest(
                cutover_id=cutover.cutover_id,
                command=CutoverCommand.SEAL_PREFLIGHT,
                proof={"command": "seal"},
                preflight_nonce=_NONCE,
                artifact_digest="a" * 64,
                backup_identity="backup-a",
            )
        )
    ).cutover
    return cutover


@pytest.mark.asyncio
async def test_production_operator_factory_migrates_atomically_through_entrypoint(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    operator_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        cutover = await _create_and_seal(operator_manager, migration_identity="migration-entrypoint-1")

        use_case = AdvanceRuntimeCutoverUseCase(create_operator_uow(operator_manager), TrafficGatewayAdapter())
        write_epoch_id = uuid.uuid4()
        token_digest = "b" * 64
        updated = (
            await use_case.execute(
                AdvanceRuntimeCutoverRequest(
                    cutover_id=cutover.cutover_id,
                    command=CutoverCommand.MIGRATE,
                    proof={"command": "migrate"},
                    preflight_nonce=_NONCE,
                    artifact_digest="a" * 64,
                    write_epoch_id=write_epoch_id,
                    epoch_token_digest=token_digest,
                    epoch_release_identity="release-migrated",
                    epoch_release_generation=7,
                )
            )
        ).cutover
        assert updated.state == CutoverState.MIGRATED

        async with owner_engine.connect() as connection:
            consumed_at = (
                await connection.execute(
                    text("SELECT consumed_at FROM runtime_preflight_artifacts WHERE nonce = :nonce"),
                    {"nonce": _NONCE},
                )
            ).scalar_one()
            assert consumed_at is not None

            active_epoch = (
                await connection.execute(
                    text("SELECT id, release_identity, release_generation FROM runtime_write_epochs WHERE active")
                )
            ).one()
            assert active_epoch[0] == write_epoch_id
            assert active_epoch[1] == "release-migrated"
            assert active_epoch[2] == 7

            trigger_count = (
                await connection.execute(
                    text("SELECT count(*) FROM pg_trigger WHERE tgname LIKE 'trg_runtime_epoch_%'")
                )
            ).scalar_one()
            assert trigger_count == 18
    finally:
        await operator_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_migration_entrypoint_rejects_replayed_nonce_at_the_repository_level(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """Prove the entrypoint's own single-use nonce semantics directly through the repository
    method (bypassing the use case's state-machine legality guard, which would otherwise reject
    a second MIGRATE attempt before ever reaching the guarded effect): replaying the same nonce
    must return False and must not re-activate a second epoch or reinstall triggers twice."""
    operator_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        cutover = await _create_and_seal(operator_manager, migration_identity="migration-entrypoint-2")

        first_uow = create_operator_uow(operator_manager)
        async with first_uow:
            db_now = await first_uow.runtime_cutover.get_db_now()
            first_write_epoch_id = uuid.uuid4()
            first_ok = await first_uow.runtime_cutover.migrate_durable_runtime_state(
                nonce=_NONCE,
                cutover=cutover,
                artifact_digest="a" * 64,
                db_now=db_now,
                write_epoch_id=first_write_epoch_id,
                token_digest="c" * 64,
                release_identity="release-first",
                release_generation=1,
            )
            await first_uow.commit()
        assert first_ok is True

        second_uow = create_operator_uow(operator_manager)
        async with second_uow:
            db_now = await second_uow.runtime_cutover.get_db_now()
            second_ok = await second_uow.runtime_cutover.migrate_durable_runtime_state(
                nonce=_NONCE,
                cutover=cutover,
                artifact_digest="a" * 64,
                db_now=db_now,
                write_epoch_id=uuid.uuid4(),
                token_digest="d" * 64,
                release_identity="release-second",
                release_generation=2,
            )
            await second_uow.commit()
        assert second_ok is False

        async with owner_engine.connect() as connection:
            active_epoch_id = (
                await connection.execute(text("SELECT id FROM runtime_write_epochs WHERE active"))
            ).scalar_one()
            assert active_epoch_id == first_write_epoch_id
    finally:
        await operator_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_operator_credential_cannot_bypass_entrypoint_with_raw_dml_or_unregistered_function(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """The identical operator credential that can call the entrypoint must fail every bypass path:
    raw DML on the control table the entrypoint writes, an ad hoc unregistered function, and a
    role switch to the runtime role. This is the required positive/negative pair for the same
    credential, proven against real Postgres grants rather than application-level checks."""
    operator_engine = create_async_engine(
        database_identity_test_credentials.operator_url(isolated_database_url),
        hide_parameters=True,
    )
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        async with owner_engine.begin() as connection:
            await connection.execute(
                text(
                    """
                    CREATE OR REPLACE FUNCTION _unregistered_probe_function()
                    RETURNS boolean
                    LANGUAGE sql
                    SECURITY DEFINER
                    AS $$ SELECT true $$
                    """
                )
            )
            await connection.execute(text("REVOKE ALL ON FUNCTION _unregistered_probe_function() FROM PUBLIC"))

        async with operator_engine.connect() as connection:
            has_entrypoint_execute = (
                await connection.execute(
                    text(
                        "SELECT has_function_privilege("
                        "current_user, "
                        f"'{CUTOVER_MIGRATION_ENTRYPOINT_FUNCTION}("
                        "varchar,uuid,varchar,varchar,varchar,varchar,char,timestamptz,uuid,char,varchar,integer)', "
                        "'EXECUTE')"
                    )
                )
            ).scalar_one()
            assert has_entrypoint_execute is True
            await connection.rollback()

        async with operator_engine.connect() as connection:
            with pytest.raises(DBAPIError):
                await connection.execute(
                    text(
                        "INSERT INTO runtime_write_epochs "
                        "(id, token_digest, release_identity, release_generation, active, created_at) "
                        "VALUES (gen_random_uuid(), :digest, 'bypass', 1, false, now())"
                    ),
                    {"digest": "e" * 64},
                )
            await connection.rollback()

        async with operator_engine.connect() as connection:
            with pytest.raises(DBAPIError):
                await connection.execute(text("SELECT _unregistered_probe_function()"))
            await connection.rollback()

        async with operator_engine.connect() as connection:
            with pytest.raises(DBAPIError):
                await connection.execute(text(f"SET ROLE {RUNTIME_DATABASE_ROLE}"))
            await connection.rollback()
    finally:
        await operator_engine.dispose()
        await owner_engine.dispose()


def test_cli_migrate_never_exposes_raw_token_or_operator_credential_in_success_failure_or_retry(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Drive the real `AdvanceCutoverCommand.handle()` in-process -- success, failure (bad
    nonce), and retry (same nonce twice) -- and assert stdout/stderr/captured logs never contain
    the raw token or the operator DB credential substring. Direct OS subprocess launches are a
    closed allowlist reserved for `tests/subprocess_e2e` (real-subprocess-resource-exit); this drives the exact same
    `handle()` entrypoint the real CLI process calls (which itself calls `asyncio.run(...)`, so
    this test must stay synchronous rather than `async def`), which is what actually emits to
    stdout/stderr/logs, so it proves the same non-disclosure property without a raw subprocess."""
    import asyncio

    from filomesa.presentation.cli.db.cutover import AdvanceCutoverCommand

    operator_url = database_identity_test_credentials.operator_url(isolated_database_url)
    operator_login = database_identity_test_credentials.operator_login
    operator_password = database_identity_test_credentials.operator_password.get_secret_value()

    async def _seed() -> RuntimeCutoverRecord:
        return await _create_and_seal(
            DatabaseManager(operator_url),
            migration_identity="migration-entrypoint-cli",
        )

    cutover = asyncio.run(_seed())

    monkeypatch.setenv(EnvVar.CUTOVER_EPOCH_TOKEN.value, _RAW_TOKEN)

    def _handle(nonce: str, *, proof_json: str = "{}") -> bool:
        capsys.readouterr()
        caplog.clear()
        args = argparse.Namespace(
            database_url=operator_url,
            cutover_id=str(cutover.cutover_id),
            transition=CutoverCommand.MIGRATE.value,
            proof_json=proof_json,
            preflight_nonce=nonce,
            artifact_digest="a" * 64,
            backup_identity=None,
            successor_deployment=None,
            successor_migration=None,
            successor_schema=None,
            successor_release=None,
            gateway_generation=None,
            close_intent_id=None,
            readback_proof=None,
            forward_fix_release=None,
            epoch_release="release-cli",
            epoch_generation=3,
        )
        return AdvanceCutoverCommand().handle(args)

    rejected_secret_proof_ok = _handle(
        _NONCE,
        proof_json=json.dumps(
            {
                "operator_login": operator_login,
                "operator_password": operator_password,
                "raw_token": _RAW_TOKEN,
            }
        ),
    )
    rejected_secret_proof_out = capsys.readouterr()
    rejected_secret_proof_log = caplog.text

    success_ok = _handle(_NONCE)
    success_out = capsys.readouterr()
    success_log = caplog.text

    failure_ok = _handle("wrong-nonce-wrong-nonce-wrong-no")
    failure_out = capsys.readouterr()
    failure_log = caplog.text

    retry_ok = _handle(_NONCE)
    retry_out = capsys.readouterr()
    retry_log = caplog.text

    for label, out, log in (
        ("success", success_out, success_log),
        ("failure", failure_out, failure_log),
        ("retry", retry_out, retry_log),
        ("rejected-secret-proof", rejected_secret_proof_out, rejected_secret_proof_log),
    ):
        combined = out.out + out.err + log
        assert _RAW_TOKEN not in combined, f"{label} leaked raw token: {combined!r}"
        assert operator_login not in combined, f"{label} leaked operator login: {combined!r}"
        assert operator_password not in combined, f"{label} leaked operator password: {combined!r}"

    assert rejected_secret_proof_ok is False
    assert success_ok is True
    assert failure_ok is False
    assert retry_ok is False

    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:

        async def _stored_proof() -> str:
            async with owner_engine.connect() as connection:
                return str(
                    (
                        await connection.execute(
                            text("SELECT proof::text FROM runtime_cutovers WHERE id = :cutover_id"),
                            {"cutover_id": cutover.cutover_id},
                        )
                    ).scalar_one()
                )

        stored_proof = asyncio.run(_stored_proof())
        assert _RAW_TOKEN not in stored_proof
        assert operator_login not in stored_proof
        assert operator_password not in stored_proof
    finally:
        asyncio.run(owner_engine.dispose())

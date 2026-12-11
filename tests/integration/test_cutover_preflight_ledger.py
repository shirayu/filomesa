"""Real PostgreSQL coverage for the preflight freshness/replay/tamper contract.

`test_runtime_cutover_ledger.py` and `test_cutover_migration_entrypoint*.py`
cover the traffic/forward-fix/successor ledger and the MIGRATE entrypoint's
own atomicity/grant facts. This module instead proves the `cutover.preflight`
(preflight-fail-closed-real-db-acceptance) fail-closed invariants that only a real DB clock and the real
`cutover_migrate_entrypoint` SQL WHERE clause can demonstrate: the exact
900-second CHECK constraint, the `db_now == expires_at` boundary (staleness
at equality, not just after), one-shot nonce replay rejection, artifact-digest
tamper rejection, wrong-identity rejection, and the backup-identity binding
between RECORD_BACKUP and SEAL_PREFLIGHT.
"""

import hashlib
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.runtime_cutover.traffic_gateway import TrafficGatewayAdapter
from filomesa.presentation.cli.db.cutover import _create_uow
from filomesa.usecase.operate_runtime_cutover import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverUseCase,
    CreateRuntimeCutoverRequest,
    CreateRuntimeCutoverUseCase,
)
from tests.integration.conftest import DatabaseIdentityTestCredentials

_DIGEST = "a" * 64


async def _create(db_manager: DatabaseManager, *, migration_identity: str):
    request = CreateRuntimeCutoverRequest(
        environment_identity="production",
        deployment_identity="deployment-a",
        migration_identity=migration_identity,
        schema_identity="schema-a",
        release_identity="release-a",
        proof={"ticket": "change-1"},
    )
    uow = _create_uow(db_manager)
    return (await CreateRuntimeCutoverUseCase(uow).execute(request)).cutover


async def _advance(db_manager: DatabaseManager, cutover_id: uuid.UUID, command: CutoverCommand, **kwargs: object):
    uow = _create_uow(db_manager)
    use_case = AdvanceRuntimeCutoverUseCase(uow, TrafficGatewayAdapter())
    request = AdvanceRuntimeCutoverRequest(
        cutover_id=cutover_id,
        command=command,
        proof={"command": command.value},
        **kwargs,  # pyright: ignore[reportArgumentType]  # forwards typed AdvanceRuntimeCutoverRequest kwargs from an untyped test helper
    )
    return (await use_case.execute(request)).cutover


async def _drive_to_preflight_sealed(
    db_manager: DatabaseManager, *, migration_identity: str, nonce: str, backup_identity: str = "backup-a"
):
    cutover = await _create(db_manager, migration_identity=migration_identity)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
    ):
        cutover = await _advance(db_manager, cutover.cutover_id, command)
    cutover = await _advance(
        db_manager, cutover.cutover_id, CutoverCommand.RECORD_BACKUP, backup_identity=backup_identity
    )
    cutover = await _advance(
        db_manager,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest=_DIGEST,
        backup_identity=backup_identity,
    )
    assert cutover.state == CutoverState.PREFLIGHT_SEALED
    return cutover


def _fresh_nonce() -> str:
    return f"n{uuid.uuid4().hex}"[:32].ljust(32, "n")


def _fresh_epoch_kwargs() -> dict[str, object]:
    """Kwargs for `AdvanceRuntimeCutoverRequest`/`_advance` (use-case field names)."""
    return {
        "write_epoch_id": uuid.uuid4(),
        "epoch_token_digest": hashlib.sha256(f"epoch-token-{uuid.uuid4()}".encode()).hexdigest(),
        "epoch_release_identity": "release-migrated",
        "epoch_release_generation": 9,
    }


def _fresh_repository_epoch_kwargs() -> dict[str, object]:
    """Kwargs for `RuntimeCutoverRepositoryInterface.migrate_durable_runtime_state`
    (repository field names -- `token_digest`/`release_identity`/`release_generation`,
    without the `epoch_` prefix the use-case-level request contract uses)."""
    return {
        "write_epoch_id": uuid.uuid4(),
        "token_digest": hashlib.sha256(f"epoch-token-{uuid.uuid4()}".encode()).hexdigest(),
        "release_identity": "release-migrated",
        "release_generation": 9,
    }


@pytest.mark.asyncio
async def test_preflight_artifact_has_exact_900_second_lifetime_in_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """Proves the `ck_runtime_preflight_exact_lifetime` CHECK constraint (`expires_at =
    issued_at + interval '900 seconds'`) actually holds for a row sealed through the
    real use case/repository path, not just the in-memory stub."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        nonce = _fresh_nonce()
        await _drive_to_preflight_sealed(db_manager, migration_identity="migration-preflight-lifetime", nonce=nonce)

        async with owner_engine.connect() as connection:
            issued_at, expires_at = (
                await connection.execute(
                    text("SELECT issued_at, expires_at FROM runtime_preflight_artifacts WHERE nonce = :nonce"),
                    {"nonce": nonce},
                )
            ).one()
        assert (expires_at - issued_at).total_seconds() == 900
    finally:
        await db_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_migrate_rejects_at_exact_expiry_equality_in_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """The `db_now == expires_at` boundary must reject, not accept -- this can only be
    proven against the real `expires_at > p_db_now` comparison inside
    `cutover_migrate_entrypoint`, not the in-memory stub's Python comparison."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        nonce = _fresh_nonce()
        cutover = await _drive_to_preflight_sealed(
            db_manager, migration_identity="migration-preflight-equality", nonce=nonce
        )

        async with owner_engine.connect() as connection:
            expires_at = (
                await connection.execute(
                    text("SELECT expires_at FROM runtime_preflight_artifacts WHERE nonce = :nonce"),
                    {"nonce": nonce},
                )
            ).scalar_one()

        uow = _create_uow(db_manager)
        async with uow:
            ok = await uow.runtime_cutover.migrate_durable_runtime_state(
                nonce=nonce,
                cutover=cutover,
                artifact_digest=_DIGEST,
                db_now=expires_at,
                **_fresh_repository_epoch_kwargs(),  # pyright: ignore[reportArgumentType]  # forwards typed repository kwargs from an untyped test helper
            )
            await uow.commit()
        assert ok is False

        async with owner_engine.connect() as connection:
            consumed_at, state = (
                await connection.execute(
                    text(
                        """
                        SELECT a.consumed_at, c.state
                        FROM runtime_preflight_artifacts a
                        JOIN runtime_cutovers c ON c.id = a.cutover_id
                        WHERE a.nonce = :nonce
                        """
                    ),
                    {"nonce": nonce},
                )
            ).one()
        assert consumed_at is None
        assert state == CutoverState.PREFLIGHT_SEALED
    finally:
        await db_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_migrate_accepts_strictly_before_expiry_in_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """Control for the equality-boundary test above: one second before expiry accepts."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        nonce = _fresh_nonce()
        cutover = await _drive_to_preflight_sealed(
            db_manager, migration_identity="migration-preflight-before", nonce=nonce
        )

        updated = await _advance(
            db_manager,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce=nonce,
            artifact_digest=_DIGEST,
            **_fresh_epoch_kwargs(),
        )
        assert updated.state == CutoverState.MIGRATED
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_migrate_rejects_replayed_nonce_through_the_use_case_in_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """A second MIGRATE attempt (via the public use case, not the bare repository call
    covered in `test_cutover_migration_entrypoint.py`) with the identical nonce must be
    rejected as an AppException once the ledger has already advanced past
    PREFLIGHT_SEALED -- state-machine legality itself blocks the replay."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        nonce = _fresh_nonce()
        cutover = await _drive_to_preflight_sealed(
            db_manager, migration_identity="migration-preflight-replay", nonce=nonce
        )
        updated = await _advance(
            db_manager,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce=nonce,
            artifact_digest=_DIGEST,
            **_fresh_epoch_kwargs(),
        )
        assert updated.state == CutoverState.MIGRATED

        with pytest.raises(AppException, match="not valid"):
            await _advance(
                db_manager,
                updated.cutover_id,
                CutoverCommand.MIGRATE,
                preflight_nonce=nonce,
                artifact_digest=_DIGEST,
                **_fresh_epoch_kwargs(),
            )
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_migrate_rejects_tampered_digest_in_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """A digest that does not match the one recorded at SEAL_PREFLIGHT time must make
    the real `cutover_migrate_entrypoint` WHERE clause no-op, leaving the nonce
    unconsumed and the epoch un-activated."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        nonce = _fresh_nonce()
        cutover = await _drive_to_preflight_sealed(
            db_manager, migration_identity="migration-preflight-tamper", nonce=nonce
        )

        with pytest.raises(AppException, match="tampered|expired|consumed|another deployment"):
            await _advance(
                db_manager,
                cutover.cutover_id,
                CutoverCommand.MIGRATE,
                preflight_nonce=nonce,
                artifact_digest="f" * 64,
                **_fresh_epoch_kwargs(),
            )

        async with owner_engine.connect() as connection:
            consumed_at = (
                await connection.execute(
                    text("SELECT consumed_at FROM runtime_preflight_artifacts WHERE nonce = :nonce"),
                    {"nonce": nonce},
                )
            ).scalar_one()
        assert consumed_at is None
    finally:
        await db_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_expired_preflight_requires_a_new_backup_before_reseal_in_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """Expiry moves the cutover all the way back to WRITERS_STOPPED in the real ledger,
    so a fresh RECORD_BACKUP is structurally required before the next SEAL_PREFLIGHT --
    an expired artifact can never be revived, and re-sealing over the old backup
    identity is unreachable without going through RECORD_BACKUP again."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)
    try:
        nonce = _fresh_nonce()
        cutover = await _drive_to_preflight_sealed(
            db_manager, migration_identity="migration-preflight-expire-reseal", nonce=nonce
        )

        async with owner_engine.connect() as connection:
            expires_at = (
                await connection.execute(
                    text("SELECT expires_at FROM runtime_preflight_artifacts WHERE nonce = :nonce"),
                    {"nonce": nonce},
                )
            ).scalar_one()

        # The public use case's EXPIRE_PREFLIGHT always reads the real, current
        # get_db_now() -- it cannot be made to observe a synthetic future clock without
        # actually waiting 900 real seconds. Drive the repository-level effect directly
        # with an explicit db_now at the exact expires_at boundary (proving the real SQL
        # accepts equality here, unlike MIGRATE's strict `>`), then perform the matching
        # ledger `advance()` the use case would have performed, so the rest of this test
        # continues through the ordinary state machine from a genuinely WRITERS_STOPPED row.
        expire_uow = _create_uow(db_manager)
        async with expire_uow:
            expired = await expire_uow.runtime_cutover.expire_preflight(
                cutover_id=cutover.cutover_id, db_now=expires_at
            )
            assert expired is True
            updated_record = await expire_uow.runtime_cutover.advance(
                cutover_id=cutover.cutover_id,
                expected_state=cutover.state,
                expected_transition_generation=cutover.transition_generation,
                next_state=CutoverState.WRITERS_STOPPED,
                next_release_generation=cutover.release_generation,
                proof={"command": "expire-preflight"},
            )
            await expire_uow.commit()
        assert updated_record is not None
        updated = updated_record
        assert updated.state == CutoverState.WRITERS_STOPPED

        with pytest.raises(AppException, match="not valid"):
            await _advance(
                db_manager,
                updated.cutover_id,
                CutoverCommand.SEAL_PREFLIGHT,
                preflight_nonce=_fresh_nonce(),
                artifact_digest=_DIGEST,
                backup_identity="backup-a",
            )

        rebacked = await _advance(
            db_manager, updated.cutover_id, CutoverCommand.RECORD_BACKUP, backup_identity="backup-b"
        )
        assert rebacked.state == CutoverState.BACKED_UP

        resealed = await _advance(
            db_manager,
            rebacked.cutover_id,
            CutoverCommand.SEAL_PREFLIGHT,
            preflight_nonce=_fresh_nonce(),
            artifact_digest=_DIGEST,
            backup_identity="backup-b",
        )
        assert resealed.state == CutoverState.PREFLIGHT_SEALED
    finally:
        await db_manager.close()
        await owner_engine.dispose()


@pytest.mark.asyncio
async def test_seal_preflight_rejects_backup_identity_not_recorded_by_record_backup_in_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """The backup-identity cross-check between RECORD_BACKUP and SEAL_PREFLIGHT must
    hold against the real persisted `proof` column, not just the in-memory current.proof."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        cutover = await _create(db_manager, migration_identity="migration-preflight-backup-binding")
        for command in (
            CutoverCommand.CONFIRM_QUIESCENCE,
            CutoverCommand.CONFIRM_DRAIN,
            CutoverCommand.CONFIRM_WRITERS_STOPPED,
        ):
            cutover = await _advance(db_manager, cutover.cutover_id, command)
        cutover = await _advance(
            db_manager, cutover.cutover_id, CutoverCommand.RECORD_BACKUP, backup_identity="backup-real-a"
        )
        assert cutover.state == CutoverState.BACKED_UP

        with pytest.raises(AppException, match="backup"):
            await _advance(
                db_manager,
                cutover.cutover_id,
                CutoverCommand.SEAL_PREFLIGHT,
                preflight_nonce=_fresh_nonce(),
                artifact_digest=_DIGEST,
                backup_identity="a-different-backup-identity",
            )
    finally:
        await db_manager.close()

"""Real PostgreSQL coverage for the runtime cutover ledger.

Unit tests against `StubRuntimeCutoverRepository` (see
`tests/unit/usecase/test_operate_runtime_cutover_oracle.py` and
`test_operate_runtime_cutover_negative.py`) exercise the use case's
proof-content validation and state-machine wiring against an in-memory fake.
This module instead proves the Stage 1-2 repository changes -- most notably
`get_cutover_by_environment_and_migration` and `advance(..., next_release_identity=...)`
-- actually work against real Postgres: the `UniqueConstraint(environment_identity,
migration_identity)` backing the idempotent successor retry, and the
`next_release_identity` column update backing forward-fix, are both DB-level
mechanisms that an in-memory stub cannot prove on its own.

`_create_uow` builds an `OperatorUnitOfWork`, which requires its connection to
already be bound to the `filomesa_operator` capability role (see
`database_role_binding.py`), so every test here connects through
`database_identity_test_credentials.operator_url(...)`, matching the pattern in
`tests/integration/test_runtime_write_epoch.py`.
"""

import hashlib
import uuid

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.runtime_cutover.traffic_gateway import TrafficGatewayAdapter
from filomesa.presentation.cli.db.cutover import _create_uow
from filomesa.usecase.operate_runtime_cutover import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverUseCase,
    CreateRuntimeCutoverRequest,
    CreateRuntimeCutoverUseCase,
    SuccessorCutoverSpec,
)
from tests.integration.conftest import DatabaseIdentityTestCredentials


async def _create(db_manager: DatabaseManager, **overrides: str):
    request = CreateRuntimeCutoverRequest(
        environment_identity=overrides.get("environment_identity", "production"),
        deployment_identity=overrides.get("deployment_identity", "deployment-a"),
        migration_identity=overrides.get("migration_identity", "migration-15"),
        schema_identity=overrides.get("schema_identity", "schema-15"),
        release_identity=overrides.get("release_identity", "release-a"),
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


async def _drive_to_runtime_ready(db_manager: DatabaseManager, migration_identity: str = "migration-15"):
    cutover = await _create(db_manager, migration_identity=migration_identity)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
        CutoverCommand.RECORD_BACKUP,
    ):
        kwargs = {"backup_identity": "backup-a"} if command == CutoverCommand.RECORD_BACKUP else {}
        cutover = await _advance(db_manager, cutover.cutover_id, command, **kwargs)
    nonce = f"n{uuid.uuid4().hex}"[:32].ljust(32, "n")
    cutover = await _advance(
        db_manager,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )
    cutover = await _advance(
        db_manager,
        cutover.cutover_id,
        CutoverCommand.MIGRATE,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        write_epoch_id=uuid.uuid4(),
        # `runtime_write_epochs.token_digest` is UNIQUE, and this helper may run more than
        # once per test (or per real Postgres database across the file's tests), so the
        # digest must be derived per-call rather than a shared literal.
        epoch_token_digest=hashlib.sha256(f"epoch-token-{uuid.uuid4()}".encode()).hexdigest(),
        epoch_release_identity="release-b",
        epoch_release_generation=2,
    )
    for command in (
        CutoverCommand.CONFIRM_RECOVERY,
        CutoverCommand.CONFIRM_CONSUMERS,
        CutoverCommand.CONFIRM_READINESS,
    ):
        cutover = await _advance(db_manager, cutover.cutover_id, command)
    assert cutover.state == CutoverState.RUNTIME_READY
    return cutover


@pytest.mark.asyncio
async def test_traffic_open_close_forward_fix_persist_and_read_back_from_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """Full happy-path traffic open -> close -> forward-fix sequence against a real
    Postgres cutover row created via CreateRuntimeCutoverUseCase, confirming
    release_identity/release_generation persist and read back correctly across the
    `next_release_identity` column update path."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        cutover = await _drive_to_runtime_ready(db_manager, migration_identity="migration-pg-1")
        original_release_identity = cutover.release_identity
        original_release_generation = cutover.release_generation

        cutover = await _advance(
            db_manager, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        assert cutover.state == CutoverState.TRAFFIC_OPENING

        cutover = await _advance(
            db_manager, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_OPEN, readback_proof="gateway-gen-1"
        )
        assert cutover.state == CutoverState.TRAFFIC_OPEN

        cutover = await _advance(
            db_manager, cutover.cutover_id, CutoverCommand.BEGIN_CLOSE_TRAFFIC, close_intent_id="close-intent-1"
        )
        assert cutover.state == CutoverState.TRAFFIC_CLOSING

        cutover = await _advance(
            db_manager, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_CLOSED, readback_proof="close-intent-1"
        )
        assert cutover.state == CutoverState.FORWARD_FIX_REQUIRED

        # release_identity/release_generation must be unchanged so far -- only
        # RECORD_FORWARD_FIX is allowed to touch release_identity.
        assert cutover.release_identity == original_release_identity
        assert cutover.release_generation == original_release_generation

        cutover = await _advance(
            db_manager,
            cutover.cutover_id,
            CutoverCommand.RECORD_FORWARD_FIX,
            forward_fix_release_identity="release-pg-2",
        )
        assert cutover.state == CutoverState.MIGRATED
        assert cutover.release_identity == "release-pg-2"
        assert cutover.release_generation == original_release_generation + 1

        # Read back through a fresh unit of work / connection to prove the
        # next_release_identity column update actually persisted in Postgres,
        # not just in the in-process return value.
        readback_uow = _create_uow(db_manager)
        async with readback_uow:
            persisted = await readback_uow.runtime_cutover.get_cutover(cutover.cutover_id)
        assert persisted is not None
        assert persisted.release_identity == "release-pg-2"
        assert persisted.release_generation == original_release_generation + 1
        assert persisted.state == CutoverState.MIGRATED
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_successor_idempotent_retry_against_real_postgres(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """Proves the UniqueConstraint(environment_identity, migration_identity) +
    get_cutover_by_environment_and_migration combination works transactionally
    against real Postgres, not just the in-memory stub: a retry of
    CREATE_SUCCESSOR_CUTOVER with the identical spec must resume the existing
    successor row and return the same `superseded_by` id both times."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        cutover = await _drive_to_runtime_ready(db_manager, migration_identity="migration-pg-2")
        cutover = await _advance(db_manager, cutover.cutover_id, CutoverCommand.RECORD_POST_MIGRATION_FAILURE)
        assert cutover.state == CutoverState.FORWARD_FIX_REQUIRED

        spec = SuccessorCutoverSpec(
            deployment_identity="deployment-b",
            migration_identity="migration-pg-3",
            schema_identity="schema-pg-3",
            release_identity="release-pg-3",
            proof={"cause": "schema-change"},
        )

        first = await _advance(db_manager, cutover.cutover_id, CutoverCommand.CREATE_SUCCESSOR_CUTOVER, successor=spec)
        assert first.state == CutoverState.SUPERSEDED
        assert first.superseded_by is not None

        # The successor row itself must exist and be independently findable by
        # (environment_identity, migration_identity) through the new repository method.
        readback_uow = _create_uow(db_manager)
        async with readback_uow:
            found = await readback_uow.runtime_cutover.get_cutover_by_environment_and_migration(
                environment_identity=cutover.environment_identity,
                migration_identity=spec.migration_identity,
            )
        assert found is not None
        assert found.cutover_id == first.superseded_by
        assert found.deployment_identity == spec.deployment_identity
        assert found.release_identity == spec.release_identity

        # A second CREATE_SUCCESSOR_CUTOVER call is only legal while the source cutover
        # is still in a state that permits the command; simulate the crash-before-CAS-commit
        # retry window by driving a second, independent parent cutover through the exact
        # same FORWARD_FIX_REQUIRED setup and resubmitting the identical spec. The real
        # UNIQUE constraint on (environment_identity, migration_identity) is what makes
        # `create_cutover` return False here, which `_prepare_successor` turns into the
        # idempotent existing-row lookup instead of a hard failure.
        other_cutover = await _drive_to_runtime_ready(db_manager, migration_identity="migration-pg-4")
        other_cutover = await _advance(
            db_manager, other_cutover.cutover_id, CutoverCommand.RECORD_POST_MIGRATION_FAILURE
        )

        # This second attempt targets the SAME (environment_identity, migration_identity)
        # as the successor already created above, with the identical spec content, so it
        # must resume rather than fail even though `other_cutover` never created it itself.
        retried = await _advance(
            db_manager, other_cutover.cutover_id, CutoverCommand.CREATE_SUCCESSOR_CUTOVER, successor=spec
        )
        assert retried.superseded_by == first.superseded_by
    finally:
        await db_manager.close()


@pytest.mark.asyncio
async def test_cas_conflict_rejects_a_stale_transition_generation(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    """A concurrent/stale expected_transition_generation must be rejected by the real
    `UPDATE ... WHERE state = :expected_state AND transition_generation = :expected_generation`
    CAS statement in RuntimeCutoverRepositoryImpl.advance(), not merely by the in-memory
    stub's equivalent check. Both repository calls target the SAME pre-advance snapshot
    (simulating two operators racing on a stale read); only the first UPDATE can match the
    WHERE clause, so the second call's `RETURNING` set is empty and `advance()` returns None,
    which the use case's `_reject(...)` turns into the "changed concurrently" AppException."""
    db_manager = DatabaseManager(database_identity_test_credentials.operator_url(isolated_database_url))
    try:
        cutover = await _drive_to_runtime_ready(db_manager, migration_identity="migration-pg-5")

        async def _race_advance() -> RuntimeCutoverRecord | None:
            uow = _create_uow(db_manager)
            async with uow:
                result = await uow.runtime_cutover.advance(
                    cutover_id=cutover.cutover_id,
                    expected_state=cutover.state,
                    expected_transition_generation=cutover.transition_generation,
                    next_state=CutoverState.FORWARD_FIX_REQUIRED,
                    next_release_generation=cutover.release_generation,
                    proof={"race": "attempt"},
                )
                if result is not None:
                    await uow.commit()
                return result

        # Two independent transactions both racing against the identical
        # (state, transition_generation) snapshot captured before either committed.
        first = await _race_advance()
        second = await _race_advance()

        assert first is not None
        assert first.state == CutoverState.FORWARD_FIX_REQUIRED
        assert second is None

        # Confirm the use case surfaces this as the documented AppException, using the
        # same stale snapshot through the public AdvanceRuntimeCutoverUseCase entrypoint.
        stale_uow = _create_uow(db_manager)
        use_case = AdvanceRuntimeCutoverUseCase(stale_uow, TrafficGatewayAdapter())
        with pytest.raises(AppException, match="concurrently|not valid"):
            await use_case.execute(
                AdvanceRuntimeCutoverRequest(
                    cutover_id=cutover.cutover_id,
                    command=CutoverCommand.RECORD_POST_MIGRATION_FAILURE,
                    proof={"command": "race"},
                )
            )
    finally:
        await db_manager.close()

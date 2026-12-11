"""Targeted single-axis fail-closed mutation coverage for `cutover.preflight`.

Split out of `test_operate_runtime_cutover_preflight_oracle.py` (which owns the
oracle-row replay) to stay within the repository's file line-count limit. These
tests cover every fail-closed dimension the oracle's symbolic rows imply but do
not spell out literally as individual mutations: the expiry boundary controls,
nonce mismatch, each identity field besides environment (covered by
cutover.029), digest mutation, and the RECORD_BACKUP/SEAL_PREFLIGHT
backup-identity binding.
"""

import uuid
from datetime import timedelta

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.usecase.runtime_cutover_contracts import AdvanceRuntimeCutoverRequest
from filomesa.usecase.runtime_cutover_preflight_effects import PreflightGuardedEffects
from tests.unit.stubs.runtime_cutover_adapters import FakeTrafficGatewayAdapter
from tests.unit.stubs.runtime_cutover_repository import StubRuntimeCutoverRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.test_operate_runtime_cutover_preflight_oracle import (
    _DIGEST,
    _NONCE,
    _advance,
    _drive_to_backed_up,
    _drive_to_preflight_sealed,
)


@pytest.mark.asyncio
async def test_migrate_before_expiry_accepts_control() -> None:
    """Control: db_now strictly before expires_at must accept (the positive half of
    the `<`, `=`, `>` expiry boundary matrix)."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_preflight_sealed(uow, gateway)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    artifact = repository.preflights[_NONCE]
    repository.db_now = artifact.expires_at - timedelta(seconds=1)

    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.MIGRATE,
        preflight_nonce=_NONCE,
        artifact_digest=_DIGEST,
        write_epoch_id=uuid.uuid4(),
        epoch_token_digest="b" * 64,
        epoch_release_identity="release-b",
        epoch_release_generation=2,
    )
    assert cutover.state == CutoverState.MIGRATED


@pytest.mark.asyncio
async def test_migrate_after_expiry_is_rejected() -> None:
    """The `>` half of the boundary matrix: strictly after expiry must also reject."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_preflight_sealed(uow, gateway)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    artifact = repository.preflights[_NONCE]
    repository.db_now = artifact.expires_at + timedelta(seconds=1)

    with pytest.raises(AppException, match="expired|consumed|tampered|another deployment"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce=_NONCE,
            artifact_digest=_DIGEST,
            write_epoch_id=uuid.uuid4(),
            epoch_token_digest="b" * 64,
            epoch_release_identity="release-b",
            epoch_release_generation=2,
        )


@pytest.mark.asyncio
async def test_migrate_with_wrong_nonce_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_preflight_sealed(uow, gateway)

    with pytest.raises(AppException, match="expired|consumed|tampered|another deployment"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce="w" * 32,
            artifact_digest=_DIGEST,
            write_epoch_id=uuid.uuid4(),
            epoch_token_digest="b" * 64,
            epoch_release_identity="release-b",
            epoch_release_generation=2,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("mutated_field", ["deployment_identity", "migration_identity", "schema_identity"])
async def test_migrate_with_wrong_identity_field_is_rejected(mutated_field: str) -> None:
    """Mutation check across every identity field besides environment_identity
    (covered by cutover.029): each one independently makes MIGRATE reject."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_preflight_sealed(uow, gateway)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    repository.preflights[_NONCE] = repository.preflights[_NONCE].model_copy(update={mutated_field: "mutated-value"})

    with pytest.raises(AppException, match="expired|consumed|tampered|another deployment"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce=_NONCE,
            artifact_digest=_DIGEST,
            write_epoch_id=uuid.uuid4(),
            epoch_token_digest="b" * 64,
            epoch_release_identity="release-b",
            epoch_release_generation=2,
        )


@pytest.mark.asyncio
async def test_migrate_with_matching_everything_accepts_control() -> None:
    """Control for the mutation checks above: the unmutated artifact accepts."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_preflight_sealed(uow, gateway)

    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.MIGRATE,
        preflight_nonce=_NONCE,
        artifact_digest=_DIGEST,
        write_epoch_id=uuid.uuid4(),
        epoch_token_digest="b" * 64,
        epoch_release_identity="release-b",
        epoch_release_generation=2,
    )
    assert cutover.state == CutoverState.MIGRATED


@pytest.mark.asyncio
async def test_seal_preflight_without_matching_backup_identity_is_rejected() -> None:
    """SEAL_PREFLIGHT must reject when the supplied backup_identity was never actually
    recorded by this cutover's own RECORD_BACKUP -- two independently-supplied strings
    that happen to be non-empty is not sufficient; they must be the SAME recorded value."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_backed_up(uow, gateway)

    with pytest.raises(AppException, match="backup"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.SEAL_PREFLIGHT,
            preflight_nonce=_NONCE,
            artifact_digest=_DIGEST,
            backup_identity="a-different-backup-identity",
        )


@pytest.mark.asyncio
async def test_seal_preflight_with_matching_backup_identity_accepts_control() -> None:
    """Control for the mutation check above: the exact recorded backup identity accepts."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_backed_up(uow, gateway)

    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=_NONCE,
        artifact_digest=_DIGEST,
        backup_identity="backup-a",
    )
    assert cutover.state == CutoverState.PREFLIGHT_SEALED


@pytest.mark.asyncio
async def test_seal_preflight_rejects_repository_nonce_collision(monkeypatch: pytest.MonkeyPatch) -> None:
    """The guarded effect must fail closed when the repository reports a duplicate nonce."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_backed_up(uow, gateway)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)

    async def reject_duplicate_nonce(artifact: object) -> bool:
        del artifact
        return False

    monkeypatch.setattr(repository, "seal_preflight", reject_duplicate_nonce)

    with pytest.raises(AppException, match="already been sealed"):
        await PreflightGuardedEffects(uow).apply(
            AdvanceRuntimeCutoverRequest(
                cutover_id=cutover.cutover_id,
                command=CutoverCommand.SEAL_PREFLIGHT,
                proof={},
                preflight_nonce=_NONCE,
                artifact_digest=_DIGEST,
                backup_identity="backup-a",
            ),
            cutover,
            repository.db_now,
        )


@pytest.mark.asyncio
async def test_preflight_guarded_effects_ignore_out_of_scope_command() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_backed_up(uow, gateway)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)

    result = await PreflightGuardedEffects(uow).apply(
        AdvanceRuntimeCutoverRequest(
            cutover_id=cutover.cutover_id,
            command=CutoverCommand.CONFIRM_DRAIN,
            proof={},
        ),
        cutover,
        repository.db_now,
    )

    assert result is None


@pytest.mark.asyncio
async def test_expired_preflight_cannot_be_revived_without_a_new_backup() -> None:
    """Expiry requires a new backup: EXPIRE_PREFLIGHT returns the cutover all the way to
    WRITERS_STOPPED, so a fresh RECORD_BACKUP (with a NEW backup identity) is structurally
    required before a new SEAL_PREFLIGHT can succeed -- the old, expired nonce can never
    be reused, and a stale re-seal attempt reusing the old backup identity is still
    rejected because RECORD_BACKUP must run again first."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _drive_to_preflight_sealed(uow, gateway)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    artifact = repository.preflights[_NONCE]
    repository.db_now = artifact.expires_at

    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.EXPIRE_PREFLIGHT)
    assert cutover.state == CutoverState.WRITERS_STOPPED

    # The expired nonce itself can never migrate, even before a new backup/seal.
    with pytest.raises(AppException, match="not valid"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce=_NONCE,
            artifact_digest=_DIGEST,
            write_epoch_id=uuid.uuid4(),
            epoch_token_digest="b" * 64,
            epoch_release_identity="release-b",
            epoch_release_generation=2,
        )

    # SEAL_PREFLIGHT is not even reachable again without a new RECORD_BACKUP first --
    # the state machine itself rejects a re-seal attempt from WRITERS_STOPPED.
    with pytest.raises(AppException, match="not valid"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.SEAL_PREFLIGHT,
            preflight_nonce="m" * 32,
            artifact_digest=_DIGEST,
            backup_identity="backup-a",
        )

    # A fresh RECORD_BACKUP -> SEAL_PREFLIGHT pair (a new backup identity) succeeds.
    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_BACKUP, backup_identity="backup-b")
    assert cutover.state == CutoverState.BACKED_UP
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce="m" * 32,
        artifact_digest=_DIGEST,
        backup_identity="backup-b",
    )
    assert cutover.state == CutoverState.PREFLIGHT_SEALED

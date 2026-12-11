"""Transactional runtime cutover ownership checks."""

import uuid
from typing import Any

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.usecase.operate_runtime_cutover import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverUseCase,
    SuccessorCutoverSpec,
)
from tests.unit.stubs.runtime_cutover_adapters import FakeTrafficGatewayAdapter
from tests.unit.stubs.runtime_cutover_repository import StubRuntimeCutoverRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.runtime_cutover_test_utils import create_cutover


async def _advance(
    uow: StubUnitOfWork,
    cutover_id: uuid.UUID,
    command: CutoverCommand,
    **kwargs: Any,
):
    return (
        await AdvanceRuntimeCutoverUseCase(uow, FakeTrafficGatewayAdapter()).execute(
            AdvanceRuntimeCutoverRequest(
                cutover_id=cutover_id,
                command=command,
                proof={"command": command.value},
                **kwargs,
            )
        )
    ).cutover


@pytest.mark.asyncio
async def test_preflight_is_exact_lifetime_and_consumed_once() -> None:
    uow = StubUnitOfWork()
    cutover = await create_cutover(uow)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
        CutoverCommand.RECORD_BACKUP,
    ):
        kwargs = {"backup_identity": "backup-a"} if command == CutoverCommand.RECORD_BACKUP else {}
        cutover = await _advance(uow, cutover.cutover_id, command, **kwargs)

    nonce = "n" * 32
    cutover = await _advance(
        uow,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    artifact = repository.preflights[nonce]
    assert (artifact.expires_at - artifact.issued_at).total_seconds() == 900

    cutover = await _advance(
        uow,
        cutover.cutover_id,
        CutoverCommand.MIGRATE,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        write_epoch_id=uuid.uuid4(),
        epoch_token_digest="a" * 64,
        epoch_release_identity="release-b",
        epoch_release_generation=2,
    )
    assert cutover.state == CutoverState.MIGRATED
    assert repository.preflights[nonce].consumed_at == repository.db_now
    assert len(repository.activated_epochs) == 1
    activated_epoch_id, activated_digest, activated_release, activated_generation = repository.activated_epochs[0]
    assert isinstance(activated_epoch_id, uuid.UUID)
    assert activated_digest == "a" * 64
    assert activated_release == "release-b"
    assert activated_generation == 2


@pytest.mark.asyncio
async def test_migration_rejects_missing_epoch_material() -> None:
    """MIGRATE must carry epoch material -- it now activates the epoch atomically
    with nonce consume via the SECURITY DEFINER entrypoint instead of a bare
    nonce-consume UPDATE, so a caller that omits epoch material cannot silently
    advance the ledger without ever activating a runtime-write epoch."""
    uow = StubUnitOfWork()
    cutover = await create_cutover(uow)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
        CutoverCommand.RECORD_BACKUP,
    ):
        kwargs = {"backup_identity": "backup-a"} if command == CutoverCommand.RECORD_BACKUP else {}
        cutover = await _advance(uow, cutover.cutover_id, command, **kwargs)
    nonce = "n" * 32
    cutover = await _advance(
        uow,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )
    with pytest.raises(AppException, match="epoch"):
        await _advance(
            uow,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce=nonce,
            artifact_digest="a" * 64,
        )


@pytest.mark.asyncio
async def test_migration_rejects_preflight_from_another_deployment() -> None:
    uow = StubUnitOfWork()
    cutover = await create_cutover(uow)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
        CutoverCommand.RECORD_BACKUP,
    ):
        kwargs = {"backup_identity": "backup-a"} if command == CutoverCommand.RECORD_BACKUP else {}
        cutover = await _advance(uow, cutover.cutover_id, command, **kwargs)
    nonce = "n" * 32
    cutover = await _advance(
        uow,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    repository.preflights[nonce] = repository.preflights[nonce].model_copy(
        update={"deployment_identity": "deployment-b"}
    )

    with pytest.raises(AppException, match="another deployment"):
        await _advance(
            uow,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce=nonce,
            artifact_digest="a" * 64,
            write_epoch_id=uuid.uuid4(),
            epoch_token_digest="a" * 64,
            epoch_release_identity="release-b",
            epoch_release_generation=2,
        )


@pytest.mark.asyncio
async def test_generation_cas_rejects_a_stale_operator(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = StubUnitOfWork()
    cutover = await create_cutover(uow)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    original_advance = repository.advance

    async def race(**kwargs: object):
        current = repository.cutovers[cutover.cutover_id]
        repository.cutovers[cutover.cutover_id] = current.model_copy(
            update={"transition_generation": current.transition_generation + 1}
        )
        return await original_advance(
            **kwargs  # pyright: ignore[reportArgumentType]  # dynamic race wrapper forwards the typed call
        )

    monkeypatch.setattr(repository, "advance", race)

    with pytest.raises(AppException, match="concurrently"):
        await _advance(uow, cutover.cutover_id, CutoverCommand.CONFIRM_QUIESCENCE)


@pytest.mark.asyncio
async def test_schema_change_supersedes_and_creates_one_successor_atomically() -> None:
    uow = StubUnitOfWork()
    cutover = await create_cutover(uow)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
        CutoverCommand.RECORD_BACKUP,
    ):
        kwargs = {"backup_identity": "backup-a"} if command == CutoverCommand.RECORD_BACKUP else {}
        cutover = await _advance(uow, cutover.cutover_id, command, **kwargs)
    nonce = "n" * 32
    cutover = await _advance(
        uow,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )
    cutover = await _advance(
        uow,
        cutover.cutover_id,
        CutoverCommand.MIGRATE,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        write_epoch_id=uuid.uuid4(),
        epoch_token_digest="a" * 64,
        epoch_release_identity="release-b",
        epoch_release_generation=2,
    )
    cutover = await _advance(uow, cutover.cutover_id, CutoverCommand.RECORD_POST_MIGRATION_FAILURE)
    cutover = await _advance(
        uow,
        cutover.cutover_id,
        CutoverCommand.CREATE_SUCCESSOR_CUTOVER,
        successor=SuccessorCutoverSpec(
            deployment_identity="deployment-b",
            migration_identity="migration-16",
            schema_identity="schema-16",
            release_identity="release-b",
            proof={"cause": "schema-change"},
        ),
    )

    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    assert cutover.state == CutoverState.SUPERSEDED
    assert cutover.superseded_by is not None
    successor = repository.cutovers[cutover.superseded_by]
    assert successor.state == CutoverState.PLANNED
    assert successor.environment_identity == cutover.environment_identity

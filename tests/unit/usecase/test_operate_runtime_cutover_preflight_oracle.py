"""Oracle-driven replay for the preflight contract item's owned rows.

This module owns `cutover.preflight` (preflight-fail-closed-real-db-acceptance): "Time before, at, and after
expiry plus nonce, hash, identity, gateway, and deployment mutations => Only
latest exact unconsumed artifact before DB expiry migrates; Invalid artifacts
have no migration effect and expiry requires a new backup".

`test_operate_runtime_cutover_oracle.py` (external-adapter-ledger-transition) replays cutover.001-010 only
as unowned setup, with no assertions on SEAL_PREFLIGHT/MIGRATE/EXPIRE_PREFLIGHT
behavior itself. This module instead makes those the object of the test: it
replays every accepted (cutover.001-010) and rejected (cutover.026-029) oracle
row mapped to this contract item's coverage rows (`preflight.fresh`,
`preflight.expiry-equality`, `preflight.replay-tamper`).

`test_operate_runtime_cutover_preflight_negative.py` (split out to stay within
the repository's file line-count limit) adds targeted single-axis mutation
tests for every fail-closed dimension the oracle's symbolic rows imply but do
not spell out literally, reusing this module's `_advance`/`_drive_to_*` helpers.
"""

import uuid
from pathlib import Path
from typing import Any

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.usecase.operate_runtime_cutover import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverUseCase,
)
from tests.unit.stubs.runtime_cutover_adapters import FakeTrafficGatewayAdapter
from tests.unit.stubs.runtime_cutover_repository import StubRuntimeCutoverRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.cutover_fixture_loader import load_cutover_rows
from tests.unit.usecase.runtime_cutover_test_utils import create_cutover

CUTOVER_MANIFEST = Path("tests/fixtures/chat_runtime/cutover/manifest.json")

# cutover.001-010: setup states through SEAL_PREFLIGHT/MIGRATE/EXPIRE_PREFLIGHT.
# cutover.026-029: the four rejected preflight-specific mutation rows.
OWNED_ROW_IDS = frozenset(f"cutover.{n:03d}" for n in (*range(1, 11), 26, 27, 28, 29))

_NONCE = "n" * 32
_DIGEST = "a" * 64


def _rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    rows.extend(load_cutover_rows(CUTOVER_MANIFEST))
    return [row for row in rows if row["row_id"] in OWNED_ROW_IDS]


_OWNED_ROWS = _rows()


def test_owned_rows_cover_every_expected_row_id() -> None:
    """Guard against silently dropping a row from this task's coverage set."""
    seen = {row["row_id"] for row in _OWNED_ROWS}
    assert seen == OWNED_ROW_IDS


async def _advance(
    uow: StubUnitOfWork,
    gateway: FakeTrafficGatewayAdapter,
    cutover_id: uuid.UUID,
    command: CutoverCommand,
    **kwargs: Any,
):
    return (
        await AdvanceRuntimeCutoverUseCase(uow, gateway).execute(
            AdvanceRuntimeCutoverRequest(
                cutover_id=cutover_id,
                command=command,
                proof={"command": command.value},
                **kwargs,
            )
        )
    ).cutover


async def _drive_to_backed_up(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter):
    cutover = await create_cutover(uow)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
    ):
        cutover = await _advance(uow, gateway, cutover.cutover_id, command)
    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_BACKUP, backup_identity="backup-a")
    assert cutover.state == CutoverState.BACKED_UP
    return cutover


async def _drive_to_preflight_sealed(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter, *, nonce: str = _NONCE):
    cutover = await _drive_to_backed_up(uow, gateway)
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest=_DIGEST,
        backup_identity="backup-a",
    )
    assert cutover.state == CutoverState.PREFLIGHT_SEALED
    return cutover


@pytest.mark.asyncio
@pytest.mark.parametrize("row", _OWNED_ROWS, ids=lambda row: str(row["row_id"]))
async def test_preflight_oracle_replay(row: dict[str, Any]) -> None:
    """Drive AdvanceRuntimeCutoverUseCase through the exact sequence to reach `row`,
    and assert its accept/reject result and next_state match the independent oracle."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    row_id = row["row_id"]
    expected_next_state = CutoverState(row["next_state"])

    if row_id in {"cutover.001", "cutover.002", "cutover.003"}:
        cutover = await create_cutover(uow)
        commands = [
            CutoverCommand.CONFIRM_QUIESCENCE,
            CutoverCommand.CONFIRM_DRAIN,
            CutoverCommand.CONFIRM_WRITERS_STOPPED,
        ]
        target_index = {"cutover.001": 1, "cutover.002": 2, "cutover.003": 3}[row_id]
        for command in commands[: target_index - 1]:
            cutover = await _advance(uow, gateway, cutover.cutover_id, command)
        cutover = await _advance(uow, gateway, cutover.cutover_id, commands[target_index - 1])
        assert cutover.state == expected_next_state
        return

    if row_id == "cutover.004":
        cutover = await create_cutover(uow)
        for command in (
            CutoverCommand.CONFIRM_QUIESCENCE,
            CutoverCommand.CONFIRM_DRAIN,
            CutoverCommand.CONFIRM_WRITERS_STOPPED,
        ):
            cutover = await _advance(uow, gateway, cutover.cutover_id, command)
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_BACKUP, backup_identity="backup-a"
        )
        assert cutover.state == expected_next_state
        return

    if row_id == "cutover.005":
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
        assert cutover.state == expected_next_state
        return

    if row_id == "cutover.006":
        # preflight-sealed --expire-preflight--> writers-stopped, once the artifact
        # has genuinely gone stale (db_now >= expires_at).
        cutover = await _drive_to_preflight_sealed(uow, gateway)
        repository = uow.runtime_cutover
        assert isinstance(repository, StubRuntimeCutoverRepository)
        artifact = repository.preflights[_NONCE]
        repository.db_now = artifact.expires_at
        cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.EXPIRE_PREFLIGHT)
        assert cutover.state == expected_next_state
        return

    if row_id == "cutover.007":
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
        assert cutover.state == expected_next_state
        return

    if row_id in {"cutover.008", "cutover.009", "cutover.010"}:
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
        commands = [
            CutoverCommand.CONFIRM_RECOVERY,
            CutoverCommand.CONFIRM_CONSUMERS,
            CutoverCommand.CONFIRM_READINESS,
        ]
        target_index = {"cutover.008": 1, "cutover.009": 2, "cutover.010": 3}[row_id]
        for command in commands[: target_index - 1]:
            cutover = await _advance(uow, gateway, cutover.cutover_id, command)
        cutover = await _advance(uow, gateway, cutover.cutover_id, commands[target_index - 1])
        assert cutover.state == expected_next_state
        return

    if row_id == "cutover.026":
        # db_now == expires_at is stale, not merely "not yet expired" -- MIGRATE must
        # reject at exact equality, and the state must stay preflight-sealed (only an
        # explicit EXPIRE_PREFLIGHT command performs the writers-stopped transition).
        cutover = await _drive_to_preflight_sealed(uow, gateway)
        repository = uow.runtime_cutover
        assert isinstance(repository, StubRuntimeCutoverRepository)
        artifact = repository.preflights[_NONCE]
        repository.db_now = artifact.expires_at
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
        assert repository.cutovers[cutover.cutover_id].state == expected_next_state
        return

    if row_id == "cutover.027":
        # A nonce consumed by a prior MIGRATE must reject a second MIGRATE attempt
        # with the same nonce (replay), leaving the ledger state unchanged.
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
        # Simulate a second cutover reaching preflight-sealed with a fresh nonce so the
        # state-machine legality check doesn't itself block a same-nonce MIGRATE replay
        # attempt from being routed into the guarded effect.
        repository = uow.runtime_cutover
        assert isinstance(repository, StubRuntimeCutoverRepository)
        repository.cutovers[cutover.cutover_id] = repository.cutovers[cutover.cutover_id].model_copy(
            update={"state": CutoverState.PREFLIGHT_SEALED}
        )
        with pytest.raises(AppException, match="expired|consumed|tampered|another deployment"):
            await _advance(
                uow,
                gateway,
                cutover.cutover_id,
                CutoverCommand.MIGRATE,
                preflight_nonce=_NONCE,
                artifact_digest=_DIGEST,
                write_epoch_id=uuid.uuid4(),
                epoch_token_digest="c" * 64,
                epoch_release_identity="release-c",
                epoch_release_generation=3,
            )
        assert repository.cutovers[cutover.cutover_id].state == expected_next_state
        return

    if row_id == "cutover.028":
        # Tampering with the artifact digest must reject MIGRATE with zero effect.
        cutover = await _drive_to_preflight_sealed(uow, gateway)
        with pytest.raises(AppException, match="expired|consumed|tampered|another deployment"):
            await _advance(
                uow,
                gateway,
                cutover.cutover_id,
                CutoverCommand.MIGRATE,
                preflight_nonce=_NONCE,
                artifact_digest="f" * 64,
                write_epoch_id=uuid.uuid4(),
                epoch_token_digest="b" * 64,
                epoch_release_identity="release-b",
                epoch_release_generation=2,
            )
        repository = uow.runtime_cutover
        assert isinstance(repository, StubRuntimeCutoverRepository)
        assert repository.cutovers[cutover.cutover_id].state == expected_next_state
        return

    if row_id == "cutover.029":
        # An artifact sealed under one environment identity must reject MIGRATE when
        # the current cutover's environment identity has since diverged.
        cutover = await _drive_to_preflight_sealed(uow, gateway)
        repository = uow.runtime_cutover
        assert isinstance(repository, StubRuntimeCutoverRepository)
        repository.preflights[_NONCE] = repository.preflights[_NONCE].model_copy(
            update={"environment_identity": "staging"}
        )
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
        assert repository.cutovers[cutover.cutover_id].state == expected_next_state
        return

    pytest.fail(f"unhandled owned preflight oracle row {row_id}")

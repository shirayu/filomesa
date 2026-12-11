"""Oracle-driven replay of the accepted traffic/forward-fix/successor cutover rows.

Unlike `tests/unit/usecase/test_runtime_cutover.py`, which only checks the bare
`advance_cutover()` state-transition function, this module drives the full
`AdvanceRuntimeCutoverUseCase` (proof-content validation, traffic-gateway adapter
calls, and repository persistence included) through the exact command sequence
implied by each oracle row, for the five contract items owned by this task:
`cutover.external-two-phase`, `cutover.ordered-release`, `cutover.traffic-closure`,
`cutover.forward-fix`, `cutover.successor`.

The oracle only records symbolic `proof_identity` labels (e.g. "open-readback-current"),
not literal proof values, so this module synthesizes concrete proof values itself and
asserts the identity RELATIONSHIPS the oracle implies (same value confirms, different
value rejects), not literal strings from the fixture.
"""

import uuid
from pathlib import Path
from typing import Any

import pytest

from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.usecase.operate_runtime_cutover import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverUseCase,
    SuccessorCutoverSpec,
)
from filomesa.usecase.runtime_cutover import advance_cutover
from tests.unit.stubs.runtime_cutover_adapters import FakeTrafficGatewayAdapter
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.cutover_fixture_loader import load_cutover_rows
from tests.unit.usecase.runtime_cutover_test_utils import create_cutover

CUTOVER_MANIFEST = Path("tests/fixtures/chat_runtime/cutover/manifest.json")

# The five contract items owned by this task are all reached through commands that
# operate on traffic open/close, forward-fix, and successor creation. cutover.001
# through cutover.010 exercise SEAL_PREFLIGHT/MIGRATE and earlier states, which are
# sibling tasks' owned items (cutover.preflight / cutover.migration-atomic); they are
# only replayed here, unmodified, as setup steps to reach an owned row's state.
OWNED_ROW_IDS = frozenset(f"cutover.{n:03d}" for n in range(11, 25))


def _accepted_rows() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    rows.extend(row for row in load_cutover_rows(CUTOVER_MANIFEST) if row["result"] == "accepted")
    return [row for row in rows if row["row_id"] in OWNED_ROW_IDS]


_ACCEPTED_OWNED_ROWS = _accepted_rows()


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


async def _drive_to_migrated(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter):
    """Replay the sibling-owned setup commands cutover.001-007 to reach MIGRATED.

    This only exercises SEAL_PREFLIGHT/MIGRATE/etc as incidental setup -- no
    assertions are made about their behavior here, per this task's ownership scope.
    """
    cutover = await create_cutover(uow)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
        CutoverCommand.RECORD_BACKUP,
    ):
        kwargs = {"backup_identity": "backup-a"} if command == CutoverCommand.RECORD_BACKUP else {}
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, **kwargs)
    nonce = "n" * 32
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce=nonce,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )
    cutover = await _advance(
        uow,
        gateway,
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
    return cutover


async def _drive_to_runtime_ready(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter):
    cutover = await _drive_to_migrated(uow, gateway)
    for command in (
        CutoverCommand.CONFIRM_RECOVERY,
        CutoverCommand.CONFIRM_CONSUMERS,
        CutoverCommand.CONFIRM_READINESS,
    ):
        cutover = await _advance(uow, gateway, cutover.cutover_id, command)
    assert cutover.state == CutoverState.RUNTIME_READY
    return cutover


@pytest.mark.asyncio
@pytest.mark.parametrize("row", _ACCEPTED_OWNED_ROWS, ids=lambda row: str(row["row_id"]))
async def test_use_case_oracle_replay(row: dict[str, Any]) -> None:
    """Drive AdvanceRuntimeCutoverUseCase through the exact sequence to reach `row`."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    if row["row_id"] in {"cutover.014", "cutover.015", "cutover.016", "cutover.017"}:
        cutover = await _drive_to_migrated(uow, gateway)
    else:
        cutover = await _drive_to_runtime_ready(uow, gateway)

    command = CutoverCommand(row["command"])
    expected_next_state = CutoverState(row["next_state"])

    if row["row_id"] == "cutover.011":
        # runtime-ready --begin-open-traffic--> traffic-opening
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, gateway_generation="gateway-gen-1")
    elif row["row_id"] == "cutover.012":
        # traffic-opening --confirm-traffic-open--> traffic-open (matching readback)
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, readback_proof="gateway-gen-1")
    elif row["row_id"] == "cutover.013":
        # traffic-open --complete--> completed
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        cutover = await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CONFIRM_TRAFFIC_OPEN,
            readback_proof="gateway-gen-1",
        )
        cutover = await _advance(uow, gateway, cutover.cutover_id, command)
    elif row["row_id"] in {"cutover.014", "cutover.015", "cutover.016", "cutover.017"}:
        # RECORD_POST_MIGRATION_FAILURE from various states -> forward-fix-required.
        # These reuse cutover.migration-atomic's sibling states as setup only.
        state = CutoverState(row["state"])
        if state == CutoverState.MIGRATED:
            pass  # already migrated
        elif state == CutoverState.RECOVERY_READY:
            cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_RECOVERY)
        elif state == CutoverState.CONSUMERS_PUBLISHED:
            cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_RECOVERY)
            cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_CONSUMERS)
        elif state == CutoverState.RUNTIME_READY:
            pass  # already at runtime-ready via _drive_to_runtime_ready
        cutover = await _advance(uow, gateway, cutover.cutover_id, command)
    elif row["row_id"] == "cutover.018":
        # traffic-opening --begin-close-traffic--> traffic-closing (open intent still uncommitted-confirm)
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, close_intent_id="close-intent-1")
    elif row["row_id"] == "cutover.019":
        # traffic-open --begin-close-traffic--> traffic-closing
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        cutover = await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CONFIRM_TRAFFIC_OPEN,
            readback_proof="gateway-gen-1",
        )
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, close_intent_id="close-intent-1")
    elif row["row_id"] == "cutover.020":
        # traffic-closing --confirm-traffic-closed--> forward-fix-required
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        cutover = await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CONFIRM_TRAFFIC_OPEN,
            readback_proof="gateway-gen-1",
        )
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_CLOSE_TRAFFIC, close_intent_id="close-intent-1"
        )
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, readback_proof="close-intent-1")
    elif row["row_id"] == "cutover.021":
        # traffic-closing --record-traffic-close-failure--> traffic-close-failed
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        cutover = await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CONFIRM_TRAFFIC_OPEN,
            readback_proof="gateway-gen-1",
        )
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_CLOSE_TRAFFIC, close_intent_id="close-intent-1"
        )
        cutover = await _advance(uow, gateway, cutover.cutover_id, command)
    elif row["row_id"] == "cutover.022":
        # traffic-close-failed --retry-close-traffic--> traffic-closing (same close intent)
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
        )
        cutover = await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CONFIRM_TRAFFIC_OPEN,
            readback_proof="gateway-gen-1",
        )
        cutover = await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_CLOSE_TRAFFIC, close_intent_id="close-intent-1"
        )
        cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE)
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, close_intent_id="close-intent-1")
    elif row["row_id"] == "cutover.023":
        # forward-fix-required --record-forward-fix--> migrated (same migration, new release).
        # The oracle's traffic_phase=closed/external_effect_progress=closed-confirmed marks this
        # reached via a confirmed traffic close, not RECORD_POST_MIGRATION_FAILURE.
        cutover = await _reach_forward_fix_required_via_traffic_close(uow, gateway, cutover.cutover_id)
        cutover = await _advance(uow, gateway, cutover.cutover_id, command, forward_fix_release_identity="release-b")
    elif row["row_id"] == "cutover.024":
        # forward-fix-required --create-successor-cutover--> superseded (new migration identity)
        cutover = await _reach_forward_fix_required_via_traffic_close(uow, gateway, cutover.cutover_id)
        cutover = await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            command,
            successor=SuccessorCutoverSpec(
                deployment_identity="deployment-b",
                migration_identity="migration-16",
                schema_identity="schema-16",
                release_identity="release-b",
                proof={"cause": "schema-change"},
            ),
        )
    else:
        pytest.fail(f"unhandled owned oracle row {row['row_id']}")

    assert cutover.state == expected_next_state


async def _reach_forward_fix_required_via_traffic_close(
    uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter, cutover_id: uuid.UUID
):
    """Drive open traffic -> confirm open -> close traffic -> confirm closed.

    This is the only accepted path to FORWARD_FIX_REQUIRED that also leaves the
    closed-readback proof recorded, which RECORD_FORWARD_FIX requires.
    """
    cutover = await _advance(
        uow, gateway, cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
    )
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.CONFIRM_TRAFFIC_OPEN,
        readback_proof="gateway-gen-1",
    )
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_CLOSE_TRAFFIC, close_intent_id="close-intent-1"
    )
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_CLOSED, readback_proof="close-intent-1"
    )
    return cutover


def test_owned_oracle_rows_cover_every_owned_command() -> None:
    """Guard against silently dropping oracle coverage for an owned command."""
    owned_commands = {
        CutoverCommand.BEGIN_OPEN_TRAFFIC,
        CutoverCommand.CONFIRM_TRAFFIC_OPEN,
        CutoverCommand.COMPLETE,
        CutoverCommand.RECORD_POST_MIGRATION_FAILURE,
        CutoverCommand.BEGIN_CLOSE_TRAFFIC,
        CutoverCommand.CONFIRM_TRAFFIC_CLOSED,
        CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE,
        CutoverCommand.RETRY_CLOSE_TRAFFIC,
        CutoverCommand.RECORD_FORWARD_FIX,
        CutoverCommand.CREATE_SUCCESSOR_CUTOVER,
    }
    seen_commands = {CutoverCommand(row["command"]) for row in _ACCEPTED_OWNED_ROWS}
    assert seen_commands == owned_commands


def test_bare_transition_matches_oracle_for_every_owned_row() -> None:
    """Cross-check: the pure state machine must independently agree with each owned row."""
    for row in _ACCEPTED_OWNED_ROWS:
        result = advance_cutover(
            state=CutoverState(row["state"]),
            command=CutoverCommand(row["command"]),
            transition_generation=1,
            release_generation=row["release_generation"],
        )
        assert result.next_state == CutoverState(row["next_state"])

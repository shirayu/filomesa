"""Negative and mutation coverage for the traffic/forward-fix/successor cutover commands.

Covers the reject cases for this task's 5 owned contract items
(`cutover.external-two-phase`, `cutover.ordered-release`, `cutover.traffic-closure`,
`cutover.forward-fix`, `cutover.successor`) that are not already exercised by
`test_operate_runtime_cutover.py` or the oracle replay in
`test_operate_runtime_cutover_oracle.py`.
"""

import uuid
from typing import Any

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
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


async def _reach_runtime_ready(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter):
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
    for command in (
        CutoverCommand.CONFIRM_RECOVERY,
        CutoverCommand.CONFIRM_CONSUMERS,
        CutoverCommand.CONFIRM_READINESS,
    ):
        cutover = await _advance(uow, gateway, cutover.cutover_id, command)
    assert cutover.state == CutoverState.RUNTIME_READY
    return cutover


async def _reach_traffic_open(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter):
    cutover = await _reach_runtime_ready(uow, gateway)
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
    )
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_OPEN, readback_proof="gateway-gen-1"
    )
    assert cutover.state == CutoverState.TRAFFIC_OPEN
    return cutover


async def _reach_traffic_closing(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter):
    cutover = await _reach_traffic_open(uow, gateway)
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_CLOSE_TRAFFIC, close_intent_id="close-intent-1"
    )
    assert cutover.state == CutoverState.TRAFFIC_CLOSING
    return cutover


async def _reach_forward_fix_required(uow: StubUnitOfWork, gateway: FakeTrafficGatewayAdapter):
    cutover = await _reach_traffic_closing(uow, gateway)
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_CLOSED, readback_proof="close-intent-1"
    )
    assert cutover.state == CutoverState.FORWARD_FIX_REQUIRED
    return cutover


# --- BEGIN_OPEN_TRAFFIC / BEGIN_CLOSE_TRAFFIC require their identity field ---------------


@pytest.mark.asyncio
async def test_begin_open_traffic_without_gateway_generation_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_runtime_ready(uow, gateway)

    with pytest.raises(AppException, match="gateway generation"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC)


@pytest.mark.asyncio
async def test_begin_close_traffic_without_close_intent_id_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_traffic_open(uow, gateway)

    with pytest.raises(AppException, match="close intent identity"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_CLOSE_TRAFFIC)


# --- CONFIRM_TRAFFIC_OPEN / CONFIRM_TRAFFIC_CLOSED require readback_proof, and it must match ---


@pytest.mark.asyncio
async def test_confirm_traffic_open_without_readback_proof_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_runtime_ready(uow, gateway)
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
    )

    with pytest.raises(AppException, match="read-back proof"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_OPEN)


@pytest.mark.asyncio
async def test_confirm_traffic_closed_without_readback_proof_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_traffic_closing(uow, gateway)

    with pytest.raises(AppException, match="read-back proof"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_CLOSED)


@pytest.mark.asyncio
@pytest.mark.parametrize("mutated_proof", ["gateway-gen-X", "gateway-gen-1x"])
async def test_confirm_traffic_open_with_mismatched_readback_proof_is_rejected(mutated_proof: str) -> None:
    """Mutation check: flipping the committed gateway generation flips accept to reject."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_runtime_ready(uow, gateway)
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
    )

    with pytest.raises(AppException, match="does not match"):
        await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_OPEN, readback_proof=mutated_proof
        )


@pytest.mark.asyncio
async def test_confirm_traffic_open_with_matching_readback_proof_accepts_control() -> None:
    """Control for the mutation check above: the unmutated proof must accept."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_runtime_ready(uow, gateway)
    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.BEGIN_OPEN_TRAFFIC, gateway_generation="gateway-gen-1"
    )

    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_OPEN, readback_proof="gateway-gen-1"
    )
    assert cutover.state == CutoverState.TRAFFIC_OPEN


@pytest.mark.asyncio
async def test_confirm_traffic_closed_with_mismatched_readback_proof_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_traffic_closing(uow, gateway)

    with pytest.raises(AppException, match="does not match"):
        await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_TRAFFIC_CLOSED, readback_proof="wrong-intent"
        )


# --- RETRY_CLOSE_TRAFFIC must reuse the exact committed close intent identity ------------------


@pytest.mark.asyncio
async def test_retry_close_traffic_with_different_close_intent_id_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_traffic_closing(uow, gateway)
    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE)
    assert cutover.state == CutoverState.TRAFFIC_CLOSE_FAILED

    with pytest.raises(AppException, match="same close intent identity"):
        await _advance(
            uow, gateway, cutover.cutover_id, CutoverCommand.RETRY_CLOSE_TRAFFIC, close_intent_id="close-intent-2"
        )


@pytest.mark.asyncio
async def test_retry_close_traffic_with_same_close_intent_id_accepts_control() -> None:
    """Control for the mutation check above: the unmutated close intent id must accept."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_traffic_closing(uow, gateway)
    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE)

    cutover = await _advance(
        uow, gateway, cutover.cutover_id, CutoverCommand.RETRY_CLOSE_TRAFFIC, close_intent_id="close-intent-1"
    )
    assert cutover.state == CutoverState.TRAFFIC_CLOSING


# --- RECORD_FORWARD_FIX requires a closed-readback proof and a new release identity ------------


@pytest.mark.asyncio
async def test_record_forward_fix_before_any_confirm_traffic_closed_is_rejected() -> None:
    """RECORD_POST_MIGRATION_FAILURE reaches FORWARD_FIX_REQUIRED without ever confirming a
    traffic close, so no closed-readback proof exists in `current.proof` -- forward-fix must
    reject even though the state machine allows the command."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_runtime_ready(uow, gateway)
    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_POST_MIGRATION_FAILURE)
    assert cutover.state == CutoverState.FORWARD_FIX_REQUIRED

    with pytest.raises(AppException, match="closed-traffic proof"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.RECORD_FORWARD_FIX,
            forward_fix_release_identity="release-b",
        )


@pytest.mark.asyncio
async def test_record_forward_fix_with_same_release_identity_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_forward_fix_required(uow, gateway)

    with pytest.raises(AppException, match="new release identity"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.RECORD_FORWARD_FIX,
            forward_fix_release_identity=cutover.release_identity,
        )


@pytest.mark.asyncio
async def test_record_forward_fix_with_new_release_identity_accepts_control() -> None:
    """Control for the mutation check above: a genuinely new release identity must accept."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_forward_fix_required(uow, gateway)

    updated = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.RECORD_FORWARD_FIX,
        forward_fix_release_identity="release-b",
    )
    assert updated.state == CutoverState.MIGRATED
    assert updated.release_identity == "release-b"


# --- CREATE_SUCCESSOR_CUTOVER: different-spec retry rejects, identical-spec retry is idempotent ---


async def _simulate_crash_after_successor_created(
    uow: StubUnitOfWork,
    gateway: FakeTrafficGatewayAdapter,
    cutover: Any,
    spec: SuccessorCutoverSpec,
):
    """Simulate a crash between the successor row's create() and the parent
    cutover's own CAS advance() commit: the successor row exists, but the parent
    cutover is still FORWARD_FIX_REQUIRED, exactly as `_prepare_successor`'s docstring
    describes. Returns the successor's cutover id."""
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    existing = await repository.get_cutover_by_environment_and_migration(
        environment_identity=cutover.environment_identity,
        migration_identity=spec.migration_identity,
    )
    assert existing is None

    successor = RuntimeCutoverRecord(
        cutover_id=uuid.uuid4(),
        state=CutoverState.PLANNED,
        environment_identity=cutover.environment_identity,
        deployment_identity=spec.deployment_identity,
        migration_identity=spec.migration_identity,
        schema_identity=spec.schema_identity,
        release_identity=spec.release_identity,
        release_generation=1,
        transition_generation=1,
        proof=spec.proof,
        created_at=repository.db_now,
        updated_at=repository.db_now,
    )
    created = await repository.create_cutover(successor)
    assert created
    # Parent cutover's own advance() never committed, so it is still FORWARD_FIX_REQUIRED.
    assert cutover.state == CutoverState.FORWARD_FIX_REQUIRED
    return successor.cutover_id


@pytest.mark.asyncio
async def test_create_successor_cutover_retried_with_different_spec_is_rejected() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_forward_fix_required(uow, gateway)

    spec = SuccessorCutoverSpec(
        deployment_identity="deployment-b",
        migration_identity="migration-16",
        schema_identity="schema-16",
        release_identity="release-b",
        proof={"cause": "schema-change"},
    )
    await _simulate_crash_after_successor_created(uow, gateway, cutover, spec)

    # A retry with a DIFFERENT release identity for the same migration identity must be
    # rejected -- it is not a retry of the same operation.
    with pytest.raises(AppException, match="different successor cutover already exists"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CREATE_SUCCESSOR_CUTOVER,
            successor=SuccessorCutoverSpec(
                deployment_identity="deployment-c",
                migration_identity="migration-16",
                schema_identity="schema-16",
                release_identity="release-c",
                proof={"cause": "schema-change-again"},
            ),
        )


@pytest.mark.asyncio
async def test_create_successor_cutover_retried_with_identical_spec_is_idempotent() -> None:
    """New Stage 2 behavior: a retry with the identical successor spec resumes the existing
    successor row and returns the same `superseded_by` cutover id, rather than failing."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_forward_fix_required(uow, gateway)

    spec = SuccessorCutoverSpec(
        deployment_identity="deployment-b",
        migration_identity="migration-16",
        schema_identity="schema-16",
        release_identity="release-b",
        proof={"cause": "schema-change"},
    )
    precreated_successor_id = await _simulate_crash_after_successor_created(uow, gateway, cutover, spec)

    # The retry resubmits the identical spec against the still-FORWARD_FIX_REQUIRED parent.
    retried = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CREATE_SUCCESSOR_CUTOVER, successor=spec)
    assert retried.state == CutoverState.SUPERSEDED
    assert retried.superseded_by == precreated_successor_id


@pytest.mark.asyncio
async def test_create_cutover_rejects_repository_duplicate_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = StubUnitOfWork()
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)

    async def reject_create(cutover: RuntimeCutoverRecord) -> bool:
        del cutover
        return False

    monkeypatch.setattr(repository, "create_cutover", reject_create)

    with pytest.raises(AppException, match="already owns"):
        await create_cutover(uow)


@pytest.mark.asyncio
async def test_advance_rejects_missing_cutover_identity() -> None:
    with pytest.raises(AppException, match="does not exist"):
        await _advance(StubUnitOfWork(), FakeTrafficGatewayAdapter(), uuid.uuid4(), CutoverCommand.CONFIRM_QUIESCENCE)


@pytest.mark.asyncio
async def test_non_successor_command_rejects_successor_payload() -> None:
    uow = StubUnitOfWork()
    cutover = await create_cutover(uow)

    with pytest.raises(AppException, match="successor is only valid"):
        await _advance(
            uow,
            FakeTrafficGatewayAdapter(),
            cutover.cutover_id,
            CutoverCommand.CONFIRM_QUIESCENCE,
            successor=SuccessorCutoverSpec(
                deployment_identity="deployment-b",
                migration_identity="migration-b",
                schema_identity="schema-b",
                release_identity="release-b",
                proof={"ticket": "change-2"},
            ),
        )

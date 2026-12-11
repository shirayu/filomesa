"""Additional focused coverage split from the sibling contract test module."""

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand
from filomesa.domain.value_objects.runtime_cutover_state import RuntimeCutoverRecord
from filomesa.usecase.operate_runtime_cutover import AdvanceRuntimeCutoverRequest, SuccessorCutoverSpec
from filomesa.usecase.runtime_cutover_traffic_effects import TrafficGuardedEffects, TrafficPostCommitEffect
from tests.unit.stubs.runtime_cutover_adapters import FakeTrafficGatewayAdapter
from tests.unit.stubs.runtime_cutover_repository import StubRuntimeCutoverRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.runtime_cutover_test_utils import create_cutover
from tests.unit.usecase.test_operate_runtime_cutover_negative import (
    _advance,
    _reach_forward_fix_required,
    _reach_traffic_closing,
)


@pytest.mark.asyncio
async def test_create_successor_requires_payload_and_rejects_application_only_shape() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_forward_fix_required(uow, gateway)

    with pytest.raises(AppException, match="requires one planned successor"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CREATE_SUCCESSOR_CUTOVER)

    with pytest.raises(AppException, match="application-only fix"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CREATE_SUCCESSOR_CUTOVER,
            successor=SuccessorCutoverSpec(
                deployment_identity="deployment-b",
                migration_identity=cutover.migration_identity,
                schema_identity=cutover.schema_identity,
                release_identity="release-b",
                proof={"ticket": "change-2"},
            ),
        )


@pytest.mark.asyncio
async def test_create_successor_rejects_concurrent_create_loss(monkeypatch: pytest.MonkeyPatch) -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_forward_fix_required(uow, gateway)
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)

    async def reject_create(successor: RuntimeCutoverRecord) -> bool:
        del successor
        return False

    monkeypatch.setattr(repository, "create_cutover", reject_create)

    with pytest.raises(AppException, match="successor cutover already exists"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.CREATE_SUCCESSOR_CUTOVER,
            successor=SuccessorCutoverSpec(
                deployment_identity="deployment-b",
                migration_identity="migration-b",
                schema_identity="schema-b",
                release_identity="release-b",
                proof={"ticket": "change-2"},
            ),
        )


@pytest.mark.asyncio
async def test_preflight_guarded_commands_reject_missing_or_stale_proofs() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await create_cutover(uow)
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.CONFIRM_QUIESCENCE,
    )
    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_DRAIN)
    cutover = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.CONFIRM_WRITERS_STOPPED)

    with pytest.raises(AppException, match="backup identity"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_BACKUP)

    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.RECORD_BACKUP,
        backup_identity="backup-a",
    )

    with pytest.raises(AppException, match="nonce, artifact digest, and backup identity"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.SEAL_PREFLIGHT)

    with pytest.raises(AppException, match="backup identity recorded"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.SEAL_PREFLIGHT,
            preflight_nonce="n" * 32,
            artifact_digest="a" * 64,
            backup_identity="backup-b",
        )

    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce="n" * 32,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )
    with pytest.raises(AppException, match="sealed preflight nonce"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.MIGRATE)
    with pytest.raises(AppException, match="epoch id"):
        await _advance(
            uow,
            gateway,
            cutover.cutover_id,
            CutoverCommand.MIGRATE,
            preflight_nonce="n" * 32,
            artifact_digest="a" * 64,
        )


@pytest.mark.asyncio
async def test_expire_preflight_rejects_when_no_expired_artifact_belongs_to_cutover() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await create_cutover(uow)
    for command in (
        CutoverCommand.CONFIRM_QUIESCENCE,
        CutoverCommand.CONFIRM_DRAIN,
        CutoverCommand.CONFIRM_WRITERS_STOPPED,
    ):
        cutover = await _advance(uow, gateway, cutover.cutover_id, command)
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.RECORD_BACKUP,
        backup_identity="backup-a",
    )
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.SEAL_PREFLIGHT,
        preflight_nonce="n" * 32,
        artifact_digest="a" * 64,
        backup_identity="backup-a",
    )

    with pytest.raises(AppException, match="No expired preflight proof"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.EXPIRE_PREFLIGHT)


@pytest.mark.asyncio
async def test_record_traffic_close_failure_preserves_committed_intent_when_present() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_traffic_closing(uow, gateway)

    failed = await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE)

    assert failed.proof["close_intent_id"] == "close-intent-1"


@pytest.mark.asyncio
async def test_record_traffic_close_failure_drops_non_string_committed_intent() -> None:
    """A corrupt proof value must not be re-committed as a resumable close intent."""
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_traffic_closing(uow, gateway)
    corrupt_current = cutover.model_copy(update={"proof": {"close_intent_id": 123}})

    preparation = await TrafficGuardedEffects(gateway).apply(
        AdvanceRuntimeCutoverRequest(
            cutover_id=cutover.cutover_id,
            command=CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE,
            proof={"command": CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE.value},
        ),
        corrupt_current,
    )

    assert preparation.proof == {"command": CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE.value}


@pytest.mark.asyncio
async def test_forward_fix_requires_new_release_identity_after_closed_readback() -> None:
    uow = StubUnitOfWork()
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _reach_forward_fix_required(uow, gateway)

    with pytest.raises(AppException, match="new application-only release identity"):
        await _advance(uow, gateway, cutover.cutover_id, CutoverCommand.RECORD_FORWARD_FIX)


@pytest.mark.asyncio
async def test_traffic_post_commit_effect_validates_required_external_identity() -> None:
    gateway = FakeTrafficGatewayAdapter()
    with pytest.raises(AppException, match="gateway generation"):
        await TrafficPostCommitEffect(
            command=CutoverCommand.BEGIN_OPEN_TRAFFIC,
            environment_identity="production",
            deployment_identity="deployment-a",
            gateway_generation=None,
            close_intent_id=None,
        ).apply(gateway)

    with pytest.raises(AppException, match="close intent identity"):
        await TrafficPostCommitEffect(
            command=CutoverCommand.BEGIN_CLOSE_TRAFFIC,
            environment_identity="production",
            deployment_identity="deployment-a",
            gateway_generation=None,
            close_intent_id=None,
        ).apply(gateway)

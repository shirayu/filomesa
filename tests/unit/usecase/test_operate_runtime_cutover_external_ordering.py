"""Post-commit ordering tests for runtime cutover external traffic effects."""

import uuid

import pytest

from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.usecase.operate_runtime_cutover import (
    AdvanceRuntimeCutoverRequest,
    AdvanceRuntimeCutoverUseCase,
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
    **kwargs: object,
):
    return (
        await AdvanceRuntimeCutoverUseCase(uow, gateway).execute(
            AdvanceRuntimeCutoverRequest(
                cutover_id=cutover_id,
                command=command,
                proof={"command": command.value},
                **kwargs,  # pyright: ignore[reportArgumentType]  # typed kwargs for command-specific request fields
            )
        )
    ).cutover


async def _reach_runtime_ready(uow: StubUnitOfWork):
    gateway = FakeTrafficGatewayAdapter()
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


def _repository(uow: StubUnitOfWork) -> StubRuntimeCutoverRepository:
    repository = uow.runtime_cutover
    assert isinstance(repository, StubRuntimeCutoverRepository)
    return repository


@pytest.mark.asyncio
async def test_begin_open_traffic_calls_adapter_after_ledger_intent_commit() -> None:
    uow = StubUnitOfWork()
    cutover = await _reach_runtime_ready(uow)
    uow.reset()

    def assert_open_intent_committed(gateway_generation: str) -> None:
        uow.assert_committed()
        persisted = _repository(uow).cutovers[cutover.cutover_id]
        assert persisted.state == CutoverState.TRAFFIC_OPENING
        assert persisted.proof["gateway_generation"] == gateway_generation

    gateway = FakeTrafficGatewayAdapter(on_commit_open=assert_open_intent_committed)

    await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.BEGIN_OPEN_TRAFFIC,
        gateway_generation="gateway-gen-1",
    )

    assert gateway.open_commits == [("production", "deployment-a", "gateway-gen-1")]


@pytest.mark.asyncio
async def test_begin_close_traffic_calls_adapter_after_ledger_intent_commit() -> None:
    uow = StubUnitOfWork()
    cutover = await _reach_runtime_ready(uow)
    gateway = FakeTrafficGatewayAdapter()
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.BEGIN_OPEN_TRAFFIC,
        gateway_generation="gateway-gen-1",
    )
    cutover = await _advance(
        uow,
        gateway,
        cutover.cutover_id,
        CutoverCommand.CONFIRM_TRAFFIC_OPEN,
        readback_proof="gateway-gen-1",
    )
    uow.reset()

    def assert_close_intent_committed(close_intent_id: str) -> None:
        uow.assert_committed()
        persisted = _repository(uow).cutovers[cutover.cutover_id]
        assert persisted.state == CutoverState.TRAFFIC_CLOSING
        assert persisted.proof["close_intent_id"] == close_intent_id

    ordering_gateway = FakeTrafficGatewayAdapter(on_commit_close=assert_close_intent_committed)

    await _advance(
        uow,
        ordering_gateway,
        cutover.cutover_id,
        CutoverCommand.BEGIN_CLOSE_TRAFFIC,
        close_intent_id="close-intent-1",
    )

    assert ordering_gateway.close_commits == [("production", "deployment-a", "close-intent-1")]

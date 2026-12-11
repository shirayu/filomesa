"""Barrier-controlled ordering proof for the public start/stop linearization lock."""

import asyncio

import pytest
from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorEvent, SupervisorState
from filomesa.domain.value_objects.runtime_supervisor import RuntimeSupervisorState
from filomesa.infrastructure.server.runtime_supervisor_lock import RuntimeSupervisorLock


class ConcurrentCall(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    event: SupervisorEvent
    cause: str | None = None
    resource_count: int = 0


class ObservedAcquisition(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    event: SupervisorEvent
    state_before: SupervisorState
    generation_before: int | None
    primary_cause_before: str | None


class ExpectedSupervisorSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    state: SupervisorState
    generation: int | None
    ready: bool
    primary_cause: str | None
    secondary_causes: tuple[str, ...] = ()


class SameSupervisorSnapshot:
    """Expected closed row that returns the current supervisor snapshot."""


_SAME_SUPERVISOR_SNAPSHOT = SameSupervisorSnapshot()

_START_STOP_EXPECTED_TRANSITIONS: dict[
    tuple[SupervisorState, SupervisorEvent],
    ExpectedSupervisorSnapshot | SameSupervisorSnapshot | type[AppException],
] = {
    (SupervisorState.NEW, SupervisorEvent.START): ExpectedSupervisorSnapshot(
        state=SupervisorState.STARTING,
        generation=1,
        ready=False,
        primary_cause=None,
    ),
    (SupervisorState.NEW, SupervisorEvent.STOP): ExpectedSupervisorSnapshot(
        state=SupervisorState.STOPPED,
        generation=None,
        ready=False,
        primary_cause=None,
    ),
    (SupervisorState.STOPPED, SupervisorEvent.START): ExpectedSupervisorSnapshot(
        state=SupervisorState.STARTING,
        generation=1,
        ready=False,
        primary_cause=None,
    ),
    (SupervisorState.STOPPED, SupervisorEvent.STOP): _SAME_SUPERVISOR_SNAPSHOT,
    (SupervisorState.STARTING, SupervisorEvent.STOP): ExpectedSupervisorSnapshot(
        state=SupervisorState.STOPPING_START,
        generation=1,
        ready=False,
        primary_cause="clean-stop",
    ),
    (SupervisorState.STOPPING_START, SupervisorEvent.STOP): _SAME_SUPERVISOR_SNAPSHOT,
    (SupervisorState.STOPPING_CLEAN, SupervisorEvent.STOP): _SAME_SUPERVISOR_SNAPSHOT,
    (SupervisorState.STOPPING_FATAL_START, SupervisorEvent.STOP): _SAME_SUPERVISOR_SNAPSHOT,
    (SupervisorState.STOPPING_FATAL_RUNTIME, SupervisorEvent.STOP): _SAME_SUPERVISOR_SNAPSHOT,
    (SupervisorState.FAILED_START, SupervisorEvent.STOP): _SAME_SUPERVISOR_SNAPSHOT,
    (SupervisorState.FAILED_RUNTIME, SupervisorEvent.STOP): _SAME_SUPERVISOR_SNAPSHOT,
    (SupervisorState.STARTING, SupervisorEvent.RUNTIME_FATAL): AppException,
    (SupervisorState.RUNNING, SupervisorEvent.RUNTIME_FATAL): ExpectedSupervisorSnapshot(
        state=SupervisorState.STOPPING_FATAL_RUNTIME,
        generation=1,
        ready=False,
        primary_cause="runtime-a",
    ),
    (SupervisorState.STOPPING_FATAL_RUNTIME, SupervisorEvent.RUNTIME_FATAL): ExpectedSupervisorSnapshot(
        state=SupervisorState.STOPPING_FATAL_RUNTIME,
        generation=1,
        ready=False,
        primary_cause="runtime-a",
        secondary_causes=("runtime-b",),
    ),
}


def _snapshot(state: RuntimeSupervisorState) -> ExpectedSupervisorSnapshot:
    return ExpectedSupervisorSnapshot(
        state=state.state,
        generation=state.generation,
        ready=state.ready,
        primary_cause=state.primary_cause,
        secondary_causes=state.secondary_causes,
    )


async def _run_waiting_calls_in_order(
    calls: tuple[ConcurrentCall, ...],
    *,
    initial_state: RuntimeSupervisorState | None = None,
) -> tuple[list[ObservedAcquisition], list[RuntimeSupervisorState | AppException]]:
    attempts = 0
    all_waiting = asyncio.Event()
    acquisition_by_event: dict[SupervisorEvent, list[ConcurrentCall]] = {}
    observed: list[ObservedAcquisition] = []

    def attempt_observer(_: SupervisorEvent) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == len(calls):
            all_waiting.set()

    def transition_observer(
        state: RuntimeSupervisorState,
        event: SupervisorEvent,
        _: str | None,
        __: int,
    ) -> None:
        call = acquisition_by_event[event].pop(0)
        observed.append(
            ObservedAcquisition(
                label=call.label,
                event=event,
                state_before=state.state,
                generation_before=state.generation,
                primary_cause_before=state.primary_cause,
            )
        )

    lock = RuntimeSupervisorLock(
        initial_state,
        attempt_observer=attempt_observer,
        transition_observer=transition_observer,
    )
    acquisition_by_event.update((call.event, []) for call in calls)

    async def consume(call: ConcurrentCall) -> RuntimeSupervisorState | AppException:
        acquisition_by_event[call.event].append(call)
        try:
            return await lock.consume(call.event, cause=call.cause, resource_count=call.resource_count)
        except AppException as exc:
            return exc

    async with lock._lock:  # noqa: SLF001
        tasks = [asyncio.create_task(consume(call)) for call in calls]
        await asyncio.wait_for(all_waiting.wait(), timeout=1)

    return observed, await asyncio.gather(*tasks)


def _expected_after_acquisition_order(
    initial: ExpectedSupervisorSnapshot,
    observed: list[ObservedAcquisition],
) -> list[ExpectedSupervisorSnapshot | type[AppException]]:
    current = initial
    expected: list[ExpectedSupervisorSnapshot | type[AppException]] = []
    for acquisition in observed:
        transition = _START_STOP_EXPECTED_TRANSITIONS[(current.state, acquisition.event)]
        if isinstance(transition, SameSupervisorSnapshot):
            transition = current
        expected.append(transition)
        if isinstance(transition, ExpectedSupervisorSnapshot):
            current = transition
    return expected


def _assert_result_matches_expected(
    result: RuntimeSupervisorState | AppException,
    expected: ExpectedSupervisorSnapshot | type[AppException],
) -> None:
    if not isinstance(expected, ExpectedSupervisorSnapshot):
        assert isinstance(result, AppException)
        return

    assert not isinstance(result, AppException)
    assert result.state == expected.state
    assert result.generation == expected.generation
    assert result.ready is expected.ready
    assert result.primary_cause == expected.primary_cause
    assert result.secondary_causes == expected.secondary_causes


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "calls,expected_labels",
    [
        (
            (
                ConcurrentCall(label="start-first", event=SupervisorEvent.START),
                ConcurrentCall(label="stop-second", event=SupervisorEvent.STOP),
            ),
            ["start-first", "stop-second"],
        ),
        (
            (
                ConcurrentCall(label="stop-first", event=SupervisorEvent.STOP),
                ConcurrentCall(label="start-second", event=SupervisorEvent.START),
            ),
            ["stop-first", "start-second"],
        ),
    ],
)
async def test_concurrent_start_stop_matrix_uses_lock_acquisition_order(
    calls: tuple[ConcurrentCall, ...],
    expected_labels: list[str],
) -> None:
    """Queued concurrent start/stop callers settle by observed lock acquisition order."""
    observed, results = await _run_waiting_calls_in_order(calls)

    assert [item.label for item in observed] == expected_labels
    expected = _expected_after_acquisition_order(
        ExpectedSupervisorSnapshot(
            state=SupervisorState.NEW,
            generation=None,
            ready=False,
            primary_cause=None,
        ),
        observed,
    )
    assert len(results) == len(expected)
    for result, expected_result in zip(results, expected, strict=True):
        _assert_result_matches_expected(result, expected_result)


@pytest.mark.asyncio
async def test_concurrent_repeated_stop_closes_without_corrupting_following_transition() -> None:
    """Repeated stop callers converge to closed results before a following start."""
    calls = (
        ConcurrentCall(label="stop-valid", event=SupervisorEvent.STOP),
        ConcurrentCall(label="stop-repeat", event=SupervisorEvent.STOP),
        ConcurrentCall(label="start-after-repeat", event=SupervisorEvent.START),
    )

    observed, results = await _run_waiting_calls_in_order(calls)

    assert [item.label for item in observed] == [
        "stop-valid",
        "stop-repeat",
        "start-after-repeat",
    ]
    expected = _expected_after_acquisition_order(
        ExpectedSupervisorSnapshot(
            state=SupervisorState.NEW,
            generation=None,
            ready=False,
            primary_cause=None,
        ),
        observed,
    )
    for result, expected_result in zip(results, expected, strict=True):
        _assert_result_matches_expected(result, expected_result)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "initial_state",
    [
        pytest.param(
            RuntimeSupervisorState(state=SupervisorState.STOPPING_START, generation=1, primary_cause="clean-stop"),
            id="stopping-start-stop",
        ),
        pytest.param(
            RuntimeSupervisorState(state=SupervisorState.STOPPING_CLEAN, generation=1, primary_cause="clean-stop"),
            id="stopping-clean-stop",
        ),
        pytest.param(
            RuntimeSupervisorState(
                state=SupervisorState.STOPPING_FATAL_START,
                generation=1,
                primary_cause="startup-failed",
            ),
            id="stopping-fatal-start-stop",
        ),
        pytest.param(
            RuntimeSupervisorState(
                state=SupervisorState.STOPPING_FATAL_RUNTIME,
                generation=1,
                primary_cause="runtime-a",
                secondary_causes=("runtime-b",),
            ),
            id="stopping-fatal-runtime-stop",
        ),
        pytest.param(RuntimeSupervisorState(state=SupervisorState.STOPPED, generation=1), id="stopped-stop"),
        pytest.param(
            RuntimeSupervisorState(
                state=SupervisorState.FAILED_START,
                generation=1,
                primary_cause="startup-failed",
            ),
            id="failed-start-stop",
        ),
        pytest.param(
            RuntimeSupervisorState(
                state=SupervisorState.FAILED_RUNTIME,
                generation=1,
                primary_cause="runtime-a",
            ),
            id="failed-runtime-stop",
        ),
    ],
)
async def test_concurrent_stop_reentry_rows_remain_closed(initial_state: RuntimeSupervisorState) -> None:
    """Every public stop reentry row stays closed under the lock."""
    observed, results = await _run_waiting_calls_in_order(
        (
            ConcurrentCall(label="stop-reentry-a", event=SupervisorEvent.STOP),
            ConcurrentCall(label="stop-reentry-b", event=SupervisorEvent.STOP),
        ),
        initial_state=initial_state,
    )

    assert [item.label for item in observed] == ["stop-reentry-a", "stop-reentry-b"]
    expected = _expected_after_acquisition_order(_snapshot(initial_state), observed)
    for result, expected_result in zip(results, expected, strict=True):
        _assert_result_matches_expected(result, expected_result)


@pytest.mark.asyncio
async def test_concurrent_runtime_fatal_uses_first_lock_acquisition_as_primary_cause() -> None:
    """Competing fatal causes keep the first lock acquisition as the primary cause."""
    initial_state = RuntimeSupervisorState(
        state=SupervisorState.RUNNING,
        generation=1,
        ready=True,
    )
    calls = (
        ConcurrentCall(label="fatal-primary", event=SupervisorEvent.RUNTIME_FATAL, cause="runtime-a"),
        ConcurrentCall(label="fatal-secondary", event=SupervisorEvent.RUNTIME_FATAL, cause="runtime-b"),
    )

    observed, results = await _run_waiting_calls_in_order(calls, initial_state=initial_state)

    assert [item.label for item in observed] == ["fatal-primary", "fatal-secondary"]
    expected = _expected_after_acquisition_order(
        ExpectedSupervisorSnapshot(
            state=SupervisorState.RUNNING,
            generation=1,
            ready=True,
            primary_cause=None,
        ),
        observed,
    )
    for result, expected_result in zip(results, expected, strict=True):
        _assert_result_matches_expected(result, expected_result)


@pytest.mark.asyncio
async def test_lock_blocks_second_caller_until_first_releases() -> None:
    """A caller holding the outer lock delays a concurrent consume() until it releases."""
    lock = RuntimeSupervisorLock()
    order: list[str] = []
    waiter_started = asyncio.Event()
    waiter_at_gate = asyncio.Event()

    async def holder() -> None:
        async with lock._lock:  # noqa: SLF001
            order.append("holder-acquire")
            waiter_started.set()
            await waiter_at_gate.wait()
            order.append("holder-release")

    async def waiter() -> None:
        await waiter_started.wait()
        order.append("waiter-consume-start")
        waiter_at_gate.set()
        await lock.consume(SupervisorEvent.START)
        order.append("waiter-consume-done")

    await asyncio.gather(holder(), waiter())

    assert order == [
        "holder-acquire",
        "waiter-consume-start",
        "holder-release",
        "waiter-consume-done",
    ]


@pytest.mark.asyncio
async def test_many_sequential_restart_cycles_produce_distinct_generations() -> None:
    """Restart cycles keep generation ownership distinct after linearized consumption."""
    lock = RuntimeSupervisorLock()
    observed_generations: list[int] = []

    for _ in range(10):
        started = await lock.consume(SupervisorEvent.START)
        assert started.generation is not None
        observed_generations.append(started.generation)
        await lock.consume(SupervisorEvent.STARTUP_SUCCEEDED)
        await lock.consume(SupervisorEvent.STOP)
        stopped = await lock.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)
        assert stopped.state == SupervisorState.STOPPED

    assert observed_generations == list(range(1, 11))

"""Closed transition coverage for mandatory runtime supervision."""

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorEvent, SupervisorState
from filomesa.domain.value_objects.runtime_supervisor import RuntimeSupervisorState


def test_clean_start_stop_has_ordered_readiness_and_zero_exit() -> None:
    starting = RuntimeSupervisorState().consume(SupervisorEvent.START)
    running = starting.consume(SupervisorEvent.STARTUP_SUCCEEDED)
    stopping = running.consume(SupervisorEvent.STOP)
    stopped = stopping.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)

    assert starting.state == SupervisorState.STARTING
    assert running.ready
    assert not stopping.ready
    assert stopped.state == SupervisorState.STOPPED
    assert stopped.exit_code == 0


def test_startup_failure_preserves_first_cause_and_exits_one() -> None:
    failed = (
        RuntimeSupervisorState()
        .consume(SupervisorEvent.START)
        .consume(SupervisorEvent.STARTUP_FAILED, cause="sweep-failed")
    )
    result = failed.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)

    assert result.state == SupervisorState.FAILED_START
    assert result.primary_cause == "sweep-failed"
    assert result.exit_code == 1


def test_runtime_fatal_closes_readiness_before_cleanup() -> None:
    running = RuntimeSupervisorState().consume(SupervisorEvent.START).consume(SupervisorEvent.STARTUP_SUCCEEDED)

    stopping = running.consume(SupervisorEvent.RUNTIME_FATAL, cause="worker-exit")
    result = stopping.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)

    assert not stopping.ready
    assert result.state == SupervisorState.FAILED_RUNTIME
    assert result.primary_cause == "worker-exit"
    assert result.exit_code == 1


def test_clean_stop_keeps_late_fatal_as_secondary() -> None:
    stopping = (
        RuntimeSupervisorState()
        .consume(SupervisorEvent.START)
        .consume(SupervisorEvent.STARTUP_SUCCEEDED)
        .consume(SupervisorEvent.STOP)
    )

    result = stopping.consume(SupervisorEvent.RUNTIME_FATAL, cause="cleanup-failed")

    assert result.primary_cause == "clean-stop"
    assert result.secondary_causes == ("cleanup-failed",)


def test_restart_uses_a_fresh_generation() -> None:
    stopped = RuntimeSupervisorState().consume(SupervisorEvent.STOP)

    restarted = stopped.consume(SupervisorEvent.START)

    assert restarted.generation == 1
    assert restarted.state == SupervisorState.STARTING


@pytest.mark.parametrize(
    "machine",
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
def test_repeated_stop_events_are_closed_results(machine: RuntimeSupervisorState) -> None:
    result = machine.consume(SupervisorEvent.STOP)

    assert result == machine


@pytest.mark.parametrize(
    ("machine", "event"),
    [
        (RuntimeSupervisorState(), SupervisorEvent.STARTUP_SUCCEEDED),
        (
            RuntimeSupervisorState().consume(SupervisorEvent.START),
            SupervisorEvent.START,
        ),
    ],
)
def test_illegal_transition_fails_closed(
    machine: RuntimeSupervisorState,
    event: SupervisorEvent,
) -> None:
    with pytest.raises(AppException):
        machine.consume(event)


def test_resource_nonzero_rejects_terminal_state() -> None:
    stopping = RuntimeSupervisorState().consume(SupervisorEvent.START).consume(SupervisorEvent.STARTUP_FAILED)

    with pytest.raises(AppException):
        stopping.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=1)


@pytest.mark.parametrize(
    ("event", "cause", "expected_secondary"),
    [
        (SupervisorEvent.STARTUP_SUCCEEDED, None, ()),
        (SupervisorEvent.STARTUP_FAILED, "late-startup-failure", ("late-startup-failure",)),
    ],
)
def test_stop_during_startup_closes_readiness_and_records_only_late_failure(
    event: SupervisorEvent,
    cause: str | None,
    expected_secondary: tuple[str, ...],
) -> None:
    stopping_start = RuntimeSupervisorState().consume(SupervisorEvent.START).consume(SupervisorEvent.STOP)

    result = stopping_start.consume(event, cause=cause)

    assert result.state == SupervisorState.STOPPING_CLEAN
    assert not result.ready
    assert result.primary_cause == "clean-stop"
    assert result.secondary_causes == expected_secondary


def test_runtime_fatal_during_fatal_shutdown_keeps_the_first_primary_cause() -> None:
    stopping = (
        RuntimeSupervisorState()
        .consume(SupervisorEvent.START)
        .consume(SupervisorEvent.STARTUP_SUCCEEDED)
        .consume(SupervisorEvent.RUNTIME_FATAL, cause="first-failure")
    )

    result = stopping.consume(SupervisorEvent.RUNTIME_FATAL, cause="second-failure")

    assert result.primary_cause == "first-failure"
    assert result.secondary_causes == ("second-failure",)


@pytest.mark.parametrize(
    ("event", "expected_state", "expected_cause"),
    [
        (SupervisorEvent.STARTUP_FAILED, SupervisorState.STOPPING_FATAL_START, "startup-failed"),
        (SupervisorEvent.RUNTIME_FATAL, SupervisorState.STOPPING_FATAL_RUNTIME, "runtime-fatal"),
    ],
)
def test_fatal_transitions_supply_closed_default_causes(
    event: SupervisorEvent,
    expected_state: SupervisorState,
    expected_cause: str,
) -> None:
    machine = RuntimeSupervisorState().consume(SupervisorEvent.START)
    if event == SupervisorEvent.RUNTIME_FATAL:
        machine = machine.consume(SupervisorEvent.STARTUP_SUCCEEDED)

    result = machine.consume(event)

    assert result.state == expected_state
    assert result.primary_cause == expected_cause
    assert not result.ready


def test_restart_after_a_completed_generation_increments_generation() -> None:
    stopped = (
        RuntimeSupervisorState()
        .consume(SupervisorEvent.START)
        .consume(SupervisorEvent.STARTUP_SUCCEEDED)
        .consume(SupervisorEvent.STOP)
        .consume(SupervisorEvent.SHUTDOWN_COMPLETE)
    )

    restarted = stopped.consume(SupervisorEvent.START)

    assert restarted.generation == 2
    assert restarted.state == SupervisorState.STARTING


def test_shutdown_complete_rejects_non_stopping_state() -> None:
    running = RuntimeSupervisorState().consume(SupervisorEvent.START).consume(SupervisorEvent.STARTUP_SUCCEEDED)

    with pytest.raises(AppException, match="does not belong to a stopping state"):
        running.consume(SupervisorEvent.SHUTDOWN_COMPLETE)


@pytest.mark.parametrize(
    "machine",
    [
        RuntimeSupervisorState(),
        RuntimeSupervisorState().consume(SupervisorEvent.START),
        RuntimeSupervisorState().consume(SupervisorEvent.START).consume(SupervisorEvent.STARTUP_SUCCEEDED),
    ],
)
def test_non_terminal_supervisor_states_have_no_exit_code(machine: RuntimeSupervisorState) -> None:
    assert machine.exit_code is None


def test_unsupported_supervisor_event_fails_closed() -> None:
    with pytest.raises(AppException, match="Unsupported runtime supervisor event"):
        RuntimeSupervisorState().consume("unknown-event")  # pyright: ignore[reportArgumentType]  # deliberately invalid closed-event value


def test_stop_rejects_unrecognized_internal_state() -> None:
    corrupted = RuntimeSupervisorState.model_construct(state="corrupted")

    with pytest.raises(AppException, match="cannot stop"):
        corrupted.consume(SupervisorEvent.STOP)


def test_runtime_fatal_rejects_inactive_generation() -> None:
    with pytest.raises(AppException, match="active runtime"):
        RuntimeSupervisorState().consume(SupervisorEvent.RUNTIME_FATAL, cause="too-early")

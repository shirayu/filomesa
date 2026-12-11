"""Independent transition coverage for the durable stream process."""

from collections.abc import Iterable

import pytest
from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import ProcessReadyEvent, ProcessState
from filomesa.usecase.chat.durable_stream_process import DurableStreamProcess, select_ready_event


class _BindControlKwargs(BaseModel):
    model_config = ConfigDict(frozen=True)

    control_prepared: bool
    ready_events: Iterable[ProcessReadyEvent]


_EXPECTED_READY_EVENTS_BY_STATE = {
    ProcessState.CLAIMED: frozenset(
        {
            ProcessReadyEvent.LEASE_LOSS,
            ProcessReadyEvent.DURABLE_STOP,
            ProcessReadyEvent.CLIENT_DEPARTURE,
        }
    ),
    ProcessState.CONTROL_READY: frozenset(
        {
            ProcessReadyEvent.LEASE_LOSS,
            ProcessReadyEvent.DURABLE_STOP,
            ProcessReadyEvent.CLIENT_DEPARTURE,
        }
    ),
    ProcessState.PROVIDER_RUNNING: frozenset(
        {
            ProcessReadyEvent.LEASE_LOSS,
            ProcessReadyEvent.DURABLE_STOP,
            ProcessReadyEvent.CLIENT_DEPARTURE,
            ProcessReadyEvent.PROVIDER_TERMINAL,
            ProcessReadyEvent.PROVIDER_CHUNK,
        }
    ),
    ProcessState.TERMINALIZING: frozenset(
        {
            ProcessReadyEvent.COMMIT_PROOF,
            ProcessReadyEvent.LEASE_LOSS,
            ProcessReadyEvent.TERMINAL_DB_FAILURE,
            ProcessReadyEvent.DURABLE_STOP,
            ProcessReadyEvent.CLIENT_DEPARTURE,
            ProcessReadyEvent.PROVIDER_TERMINAL,
        }
    ),
}


def _running() -> DurableStreamProcess:
    return DurableStreamProcess().bind_control().start_provider()


def test_claimed_lifecycle_input_wins_when_ready_subset_is_empty() -> None:
    result = DurableStreamProcess().bind_control()

    assert result.state == ProcessState.CONTROL_READY
    assert result.terminal_input is None


def test_control_ready_lifecycle_input_wins_when_ready_subset_is_empty() -> None:
    result = DurableStreamProcess().bind_control().start_provider()

    assert result.state == ProcessState.PROVIDER_RUNNING
    assert result.terminal_input is None


def test_claimed_ready_event_preempts_lifecycle_input_even_when_both_present() -> None:
    result = DurableStreamProcess().bind_control(
        control_prepared=True,
        ready_events={ProcessReadyEvent.DURABLE_STOP},
    )

    assert result.state == ProcessState.TERMINALIZING
    assert result.terminal_input == ProcessReadyEvent.DURABLE_STOP


def test_control_ready_lease_loss_discards_progress_and_moves_to_cleanup() -> None:
    control_ready = DurableStreamProcess().bind_control()

    result = control_ready.start_provider(
        control_yielded=True,
        ready_events={ProcessReadyEvent.LEASE_LOSS},
    )

    assert result.state == ProcessState.CLEANING
    assert result.terminal_input is None


@pytest.mark.parametrize(
    ("bind_kwargs",),
    [
        (_BindControlKwargs(control_prepared=False, ready_events=()),),
        (_BindControlKwargs(control_prepared=True, ready_events={ProcessReadyEvent.PROVIDER_CHUNK}),),
        (_BindControlKwargs(control_prepared=True, ready_events={ProcessReadyEvent.COMMIT_PROOF}),),
    ],
)
def test_claimed_illegal_input_fails_closed(bind_kwargs: _BindControlKwargs) -> None:
    with pytest.raises(AppException):
        DurableStreamProcess().bind_control(**bind_kwargs.model_dump())


def test_durable_stop_wins_over_simultaneous_provider_input() -> None:
    running = _running()

    result = running.consume_ready(
        {
            ProcessReadyEvent.PROVIDER_CHUNK,
            ProcessReadyEvent.PROVIDER_TERMINAL,
            ProcessReadyEvent.DURABLE_STOP,
        }
    )

    assert result.state == ProcessState.TERMINALIZING
    assert result.terminal_input == ProcessReadyEvent.DURABLE_STOP


def test_provider_terminal_is_fixed_and_late_terminal_input_cannot_replace_it() -> None:
    terminalizing = _running().consume_ready({ProcessReadyEvent.PROVIDER_TERMINAL})

    result = terminalizing.consume_ready({ProcessReadyEvent.DURABLE_STOP})

    assert result == terminalizing


def test_commit_proof_moves_terminalizing_process_to_cleanup() -> None:
    terminalizing = _running().consume_ready({ProcessReadyEvent.DURABLE_STOP})

    result = terminalizing.consume_ready({ProcessReadyEvent.COMMIT_PROOF})

    assert result.state == ProcessState.CLEANING
    assert result.terminal_input == ProcessReadyEvent.DURABLE_STOP
    assert result.finish_cleanup().state == ProcessState.FINISHED


def test_lease_loss_discards_provider_progress_and_moves_to_cleanup() -> None:
    result = _running().consume_ready({ProcessReadyEvent.LEASE_LOSS, ProcessReadyEvent.PROVIDER_CHUNK})

    assert result.state == ProcessState.CLEANING
    assert result.terminal_input is None


def test_provider_chunk_keeps_provider_running_without_terminal_input() -> None:
    running = _running()

    result = running.consume_ready({ProcessReadyEvent.PROVIDER_CHUNK})

    assert result == running


def test_consume_ready_rejects_non_consuming_state_and_finish_requires_cleanup() -> None:
    with pytest.raises(AppException, match="cannot consume ready events"):
        DurableStreamProcess().consume_ready({ProcessReadyEvent.DURABLE_STOP})

    with pytest.raises(AppException, match="Expected process state"):
        DurableStreamProcess().finish_cleanup()


@pytest.mark.parametrize("state", tuple(_EXPECTED_READY_EVENTS_BY_STATE))
@pytest.mark.parametrize("event", tuple(ProcessReadyEvent))
def test_ready_event_singletons_match_contract_state_table(
    state: ProcessState,
    event: ProcessReadyEvent,
) -> None:
    if event in _EXPECTED_READY_EVENTS_BY_STATE[state]:
        assert select_ready_event(state, {event}) == event
        return

    with pytest.raises(AppException):
        select_ready_event(state, {event})


@pytest.mark.parametrize(
    ("state", "ready"),
    [
        (ProcessState.PROVIDER_RUNNING, set[ProcessReadyEvent]()),
        (ProcessState.PROVIDER_RUNNING, {ProcessReadyEvent.COMMIT_PROOF}),
        (ProcessState.TERMINALIZING, {ProcessReadyEvent.PROVIDER_CHUNK}),
    ],
)
def test_illegal_ready_subset_fails_closed(
    state: ProcessState,
    ready: set[ProcessReadyEvent],
) -> None:
    with pytest.raises(AppException):
        select_ready_event(state, ready)

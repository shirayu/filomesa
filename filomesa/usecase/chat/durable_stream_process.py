"""Pure transition rules for one durable provider stream process."""

from __future__ import annotations

from collections.abc import Iterable
from typing import NoReturn

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import (
    PROCESS_READY_PRIORITY,
    ProcessReadyEvent,
    ProcessState,
)

_PREEMPTIBLE_READY_EVENTS = frozenset(
    {
        ProcessReadyEvent.LEASE_LOSS,
        ProcessReadyEvent.DURABLE_STOP,
        ProcessReadyEvent.CLIENT_DEPARTURE,
    }
)

_READY_EVENTS_BY_STATE: dict[ProcessState, frozenset[ProcessReadyEvent]] = {
    ProcessState.CLAIMED: _PREEMPTIBLE_READY_EVENTS,
    ProcessState.CONTROL_READY: _PREEMPTIBLE_READY_EVENTS,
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
    ProcessState.CLEANING: frozenset(),
    ProcessState.FINISHED: frozenset(),
}

_TERMINAL_INPUTS = frozenset(
    {
        ProcessReadyEvent.DURABLE_STOP,
        ProcessReadyEvent.CLIENT_DEPARTURE,
        ProcessReadyEvent.PROVIDER_TERMINAL,
    }
)


class DurableStreamProcess(BaseModel):
    """Immutable process state with first-terminal-input ownership."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: ProcessState = ProcessState.CLAIMED
    terminal_input: ProcessReadyEvent | None = None

    def bind_control(
        self,
        *,
        control_prepared: bool = True,
        ready_events: Iterable[ProcessReadyEvent] = (),
    ) -> DurableStreamProcess:
        return self._consume_claimed_or_control_ready(
            state=ProcessState.CLAIMED,
            lifecycle_present=control_prepared,
            ready_events=ready_events,
            next_state=ProcessState.CONTROL_READY,
        )

    def start_provider(
        self,
        *,
        control_yielded: bool = True,
        ready_events: Iterable[ProcessReadyEvent] = (),
    ) -> DurableStreamProcess:
        return self._consume_claimed_or_control_ready(
            state=ProcessState.CONTROL_READY,
            lifecycle_present=control_yielded,
            ready_events=ready_events,
            next_state=ProcessState.PROVIDER_RUNNING,
        )

    def consume_ready(self, ready_events: Iterable[ProcessReadyEvent]) -> DurableStreamProcess:
        selected = select_ready_event(self.state, ready_events)
        if self.state == ProcessState.PROVIDER_RUNNING:
            return self._consume_provider_input(selected)
        if self.state == ProcessState.TERMINALIZING:
            return self._consume_terminalizing_input(selected)
        _contract_failure("Process state cannot consume ready events")

    def finish_cleanup(self) -> DurableStreamProcess:
        self._require_state(ProcessState.CLEANING)
        return self.model_copy(update={"state": ProcessState.FINISHED})

    def _consume_claimed_or_control_ready(
        self,
        *,
        state: ProcessState,
        lifecycle_present: bool,
        ready_events: Iterable[ProcessReadyEvent],
        next_state: ProcessState,
    ) -> DurableStreamProcess:
        self._require_state(state)
        ready = frozenset(ready_events)
        allowed = _READY_EVENTS_BY_STATE[state]
        if not ready.issubset(allowed):
            _contract_failure("Illegal ready-event subset for durable stream state")
        if not ready and not lifecycle_present:
            _contract_failure("Empty input for durable stream state")
        if not ready:
            return self.model_copy(update={"state": next_state})
        selected = next(event for event in PROCESS_READY_PRIORITY if event in ready)
        return self._consume_provider_input(selected)

    def _consume_provider_input(self, selected: ProcessReadyEvent) -> DurableStreamProcess:
        if selected == ProcessReadyEvent.PROVIDER_CHUNK:
            return self
        if selected in _TERMINAL_INPUTS:
            return self.model_copy(
                update={
                    "state": ProcessState.TERMINALIZING,
                    "terminal_input": selected,
                }
            )
        return self.model_copy(update={"state": ProcessState.CLEANING})

    def _consume_terminalizing_input(self, selected: ProcessReadyEvent) -> DurableStreamProcess:
        if selected in _TERMINAL_INPUTS:
            return self
        return self.model_copy(update={"state": ProcessState.CLEANING})

    def _require_state(self, expected: ProcessState) -> None:
        if self.state != expected:
            _contract_failure(f"Expected process state {expected}")


def select_ready_event(
    state: ProcessState,
    ready_events: Iterable[ProcessReadyEvent],
) -> ProcessReadyEvent:
    ready = frozenset(ready_events)
    allowed = _READY_EVENTS_BY_STATE[state]
    if not ready or not ready.issubset(allowed):
        _contract_failure("Illegal ready-event subset for durable stream state")
    return next(event for event in PROCESS_READY_PRIORITY if event in ready)


def _contract_failure(message: str) -> NoReturn:
    raise AppException(ServerErrorCode.INTERNAL_ERROR, message)

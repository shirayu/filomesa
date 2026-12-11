"""Closed, forward-only transition rules for the operator cutover ledger."""

from typing import NoReturn

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import CutoverCommand, CutoverState
from filomesa.domain.value_objects.runtime_cutover_identifiers import ReleaseGeneration, TransitionGeneration

_NEXT_STATE: dict[tuple[CutoverState, CutoverCommand], CutoverState] = {
    (CutoverState.PLANNED, CutoverCommand.CONFIRM_QUIESCENCE): CutoverState.QUIESCED,
    (CutoverState.QUIESCED, CutoverCommand.CONFIRM_DRAIN): CutoverState.DRAINED,
    (CutoverState.DRAINED, CutoverCommand.CONFIRM_WRITERS_STOPPED): CutoverState.WRITERS_STOPPED,
    (CutoverState.WRITERS_STOPPED, CutoverCommand.RECORD_BACKUP): CutoverState.BACKED_UP,
    (CutoverState.BACKED_UP, CutoverCommand.SEAL_PREFLIGHT): CutoverState.PREFLIGHT_SEALED,
    (CutoverState.PREFLIGHT_SEALED, CutoverCommand.EXPIRE_PREFLIGHT): CutoverState.WRITERS_STOPPED,
    (CutoverState.PREFLIGHT_SEALED, CutoverCommand.MIGRATE): CutoverState.MIGRATED,
    (CutoverState.MIGRATED, CutoverCommand.CONFIRM_RECOVERY): CutoverState.RECOVERY_READY,
    (CutoverState.RECOVERY_READY, CutoverCommand.CONFIRM_CONSUMERS): CutoverState.CONSUMERS_PUBLISHED,
    (CutoverState.CONSUMERS_PUBLISHED, CutoverCommand.CONFIRM_READINESS): CutoverState.RUNTIME_READY,
    (CutoverState.RUNTIME_READY, CutoverCommand.BEGIN_OPEN_TRAFFIC): CutoverState.TRAFFIC_OPENING,
    (CutoverState.TRAFFIC_OPENING, CutoverCommand.CONFIRM_TRAFFIC_OPEN): CutoverState.TRAFFIC_OPEN,
    (CutoverState.TRAFFIC_OPEN, CutoverCommand.COMPLETE): CutoverState.COMPLETED,
    (CutoverState.MIGRATED, CutoverCommand.RECORD_POST_MIGRATION_FAILURE): CutoverState.FORWARD_FIX_REQUIRED,
    (CutoverState.RECOVERY_READY, CutoverCommand.RECORD_POST_MIGRATION_FAILURE): CutoverState.FORWARD_FIX_REQUIRED,
    (CutoverState.CONSUMERS_PUBLISHED, CutoverCommand.RECORD_POST_MIGRATION_FAILURE): CutoverState.FORWARD_FIX_REQUIRED,
    (CutoverState.RUNTIME_READY, CutoverCommand.RECORD_POST_MIGRATION_FAILURE): CutoverState.FORWARD_FIX_REQUIRED,
    (CutoverState.TRAFFIC_OPENING, CutoverCommand.BEGIN_CLOSE_TRAFFIC): CutoverState.TRAFFIC_CLOSING,
    (CutoverState.TRAFFIC_OPEN, CutoverCommand.BEGIN_CLOSE_TRAFFIC): CutoverState.TRAFFIC_CLOSING,
    (CutoverState.TRAFFIC_CLOSING, CutoverCommand.CONFIRM_TRAFFIC_CLOSED): CutoverState.FORWARD_FIX_REQUIRED,
    (
        CutoverState.TRAFFIC_CLOSING,
        CutoverCommand.RECORD_TRAFFIC_CLOSE_FAILURE,
    ): CutoverState.TRAFFIC_CLOSE_FAILED,
    (CutoverState.TRAFFIC_CLOSE_FAILED, CutoverCommand.RETRY_CLOSE_TRAFFIC): CutoverState.TRAFFIC_CLOSING,
    (CutoverState.FORWARD_FIX_REQUIRED, CutoverCommand.RECORD_FORWARD_FIX): CutoverState.MIGRATED,
    (CutoverState.FORWARD_FIX_REQUIRED, CutoverCommand.CREATE_SUCCESSOR_CUTOVER): CutoverState.SUPERSEDED,
}


class CutoverTransition(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    previous_state: CutoverState
    command: CutoverCommand
    next_state: CutoverState
    previous_transition_generation: TransitionGeneration
    next_transition_generation: TransitionGeneration
    previous_release_generation: ReleaseGeneration
    next_release_generation: ReleaseGeneration


def advance_cutover(
    *,
    state: CutoverState,
    command: CutoverCommand,
    transition_generation: TransitionGeneration,
    release_generation: ReleaseGeneration,
) -> CutoverTransition:
    next_state = _NEXT_STATE.get((state, command))
    if next_state is None:
        _reject("Cutover command is not valid for the current state")
    next_release_generation = (
        release_generation + 1 if command == CutoverCommand.RECORD_FORWARD_FIX else release_generation
    )
    return CutoverTransition(
        previous_state=state,
        command=command,
        next_state=next_state,
        previous_transition_generation=transition_generation,
        next_transition_generation=transition_generation + 1,
        previous_release_generation=release_generation,
        next_release_generation=next_release_generation,
    )


def _reject(message: str) -> NoReturn:
    raise AppException(ValidationErrorCode.FIELD_INVALID, message)

"""Pure lifecycle transitions for mandatory runtime supervision."""

from typing import NoReturn

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorEvent, SupervisorState
from filomesa.domain.value_objects.identifiers import SupervisorGeneration


class RuntimeSupervisorState(BaseModel):
    """First-primary lifecycle state with explicit readiness ownership."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state: SupervisorState = SupervisorState.NEW
    generation: SupervisorGeneration | None = None
    ready: bool = False
    primary_cause: str | None = None
    secondary_causes: tuple[str, ...] = ()

    @property
    def exit_code(self) -> int | None:
        if self.state == SupervisorState.STOPPED:
            return 0
        if self.state in (SupervisorState.FAILED_START, SupervisorState.FAILED_RUNTIME):
            return 1
        return None

    def consume(
        self,
        event: SupervisorEvent,
        *,
        cause: str | None = None,
        resource_count: int = 0,
    ) -> RuntimeSupervisorState:
        if event == SupervisorEvent.START:
            return self._start()
        if event == SupervisorEvent.STOP:
            return self._stop()
        if event in (SupervisorEvent.STARTUP_SUCCEEDED, SupervisorEvent.STARTUP_FAILED):
            return self._startup_outcome(event, cause)
        if event == SupervisorEvent.RUNTIME_FATAL:
            return self._runtime_fatal(cause)
        if event == SupervisorEvent.SHUTDOWN_COMPLETE:
            return self._shutdown_complete(resource_count)
        _reject("Unsupported runtime supervisor event")

    def _start(self) -> RuntimeSupervisorState:
        if self.state not in (SupervisorState.NEW, SupervisorState.STOPPED):
            _reject("Runtime supervisor generation is already active")
        next_generation = 1 if self.generation is None else self.generation + 1
        return self.model_copy(
            update={
                "state": SupervisorState.STARTING,
                "generation": next_generation,
                "ready": False,
                "primary_cause": None,
                "secondary_causes": (),
            }
        )

    def _stop(self) -> RuntimeSupervisorState:
        if self.state == SupervisorState.NEW:
            return self.model_copy(update={"state": SupervisorState.STOPPED})
        if self.state == SupervisorState.STARTING:
            return self.model_copy(
                update={
                    "state": SupervisorState.STOPPING_START,
                    "primary_cause": "clean-stop",
                }
            )
        if self.state == SupervisorState.RUNNING:
            return self.model_copy(
                update={
                    "state": SupervisorState.STOPPING_CLEAN,
                    "ready": False,
                    "primary_cause": "clean-stop",
                }
            )
        if self.state in (
            SupervisorState.STOPPING_START,
            SupervisorState.STOPPING_CLEAN,
            SupervisorState.STOPPING_FATAL_START,
            SupervisorState.STOPPING_FATAL_RUNTIME,
            SupervisorState.STOPPED,
            SupervisorState.FAILED_START,
            SupervisorState.FAILED_RUNTIME,
        ):
            return self
        _reject("Runtime supervisor cannot stop from the current state")

    def _startup_outcome(
        self,
        event: SupervisorEvent,
        cause: str | None,
    ) -> RuntimeSupervisorState:
        if self.state == SupervisorState.STARTING:
            if event == SupervisorEvent.STARTUP_SUCCEEDED:
                return self.model_copy(update={"state": SupervisorState.RUNNING, "ready": True})
            return self.model_copy(
                update={
                    "state": SupervisorState.STOPPING_FATAL_START,
                    "ready": False,
                    "primary_cause": cause or "startup-failed",
                }
            )
        if self.state == SupervisorState.STOPPING_START:
            secondary = self.secondary_causes
            if event == SupervisorEvent.STARTUP_FAILED:
                secondary = (*secondary, cause or "startup-failed")
            return self.model_copy(
                update={
                    "state": SupervisorState.STOPPING_CLEAN,
                    "ready": False,
                    "secondary_causes": secondary,
                }
            )
        _reject("Startup outcome does not belong to the current generation")

    def _runtime_fatal(self, cause: str | None) -> RuntimeSupervisorState:
        fatal_cause = cause or "runtime-fatal"
        if self.state == SupervisorState.RUNNING:
            return self.model_copy(
                update={
                    "state": SupervisorState.STOPPING_FATAL_RUNTIME,
                    "ready": False,
                    "primary_cause": fatal_cause,
                }
            )
        if self.state in (
            SupervisorState.STOPPING_CLEAN,
            SupervisorState.STOPPING_FATAL_START,
            SupervisorState.STOPPING_FATAL_RUNTIME,
        ):
            return self.model_copy(update={"secondary_causes": (*self.secondary_causes, fatal_cause)})
        _reject("Runtime fatal event does not belong to an active runtime")

    def _shutdown_complete(self, resource_count: int) -> RuntimeSupervisorState:
        if resource_count != 0:
            _reject("Runtime supervisor cannot finish with live resources")
        terminal_by_stopping_state = {
            SupervisorState.STOPPING_CLEAN: SupervisorState.STOPPED,
            SupervisorState.STOPPING_FATAL_START: SupervisorState.FAILED_START,
            SupervisorState.STOPPING_FATAL_RUNTIME: SupervisorState.FAILED_RUNTIME,
        }
        terminal = terminal_by_stopping_state.get(self.state)
        if terminal is None:
            _reject("Shutdown completion does not belong to a stopping state")
        return self.model_copy(update={"state": terminal, "ready": False})


def _reject(message: str) -> NoReturn:
    raise AppException(ServerErrorCode.INTERNAL_ERROR, message)

"""Process-level runtime-resource fatal handoff sink."""

from __future__ import annotations

from typing import Any


class AppStateRuntimeResourceSupervisor:
    """Hand runtime-resource fatal producer identities to the process-level fatal consumer.

    When `state.runtime_fatal_consumer` (`RuntimeFatalCleanupCoordinator`, fallback-runtime-fatal-handoff) is
    wired, the identity is consumed exactly once into unready/bounded-cleanup. Lightweight
    states without a wired consumer (e.g. dependency-injection unit tests) fall back to
    recording causes directly on state, preserving the prior producer-only behavior.
    """

    def __init__(self, state: Any) -> None:
        self._state = state

    def emit_runtime_resource_fatal(self, *, cause: str) -> None:
        consumer = getattr(self._state, "runtime_fatal_consumer", None)
        if consumer is not None:
            consumer.consume_fatal(cause=cause)
            return
        existing = getattr(self._state, "runtime_resource_fatal_causes", ())
        self._state.runtime_resource_fatal_causes = (*existing, cause)

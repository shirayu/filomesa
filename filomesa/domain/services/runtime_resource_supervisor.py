"""Domain contract for handing runtime-resource fatal identity to the process supervisor."""

from __future__ import annotations

from typing import Protocol


class RuntimeResourceSupervisorInterface(Protocol):
    """Receives the exactly-once runtime-resource fatal handoff from request-scoped stream cleanup.

    cleanup-product-runtime-fatal-producer owns the producer handoff.
    fallback-runtime-fatal-handoff owns the consumer behavior on the receiving end:
    unready, new-serve rejection, and bounded cleanup. real-subprocess-resource-exit
    owns real subprocess exit/resource integration.
    """

    def emit_runtime_resource_fatal(self, *, cause: str) -> None:
        """Hand the original failure identity to the supervisor as a runtime-resource fatal.

        The supervisor consumes only the first identity it receives; later calls (whether
        duplicates or a different cause) must not replace or discard that first identity.
        """
        ...

"""Domain contract for application-owned background task submission."""

from __future__ import annotations

from collections.abc import Coroutine
from typing import Any, Protocol


class BackgroundTaskSupervisorInterface(Protocol):
    """Owns short-lived application background tasks until completion or shutdown."""

    def submit(self, name: str, coro: Coroutine[Any, Any, Any]) -> str:
        """Submit a coroutine and return the supervisor-owned run ID."""
        ...

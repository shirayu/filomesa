"""Script steps supported by the deterministic E2E OpenAI mock."""

from __future__ import annotations

import json
import threading
from typing import Any, TypeGuard

from filomesa.domain.value_objects.identifiers import DurationSeconds


class ScriptDisconnect:
    """Close the upstream provider connection after earlier scripted chunks."""


class ScriptGate:
    """Test-owned barrier that pauses a scripted mock response until released.

    The mock marks the gate entered before waiting. Tests synchronize on that
    edge instead of relying on a fixed delay, then release the response after
    exercising a concurrent browser action.
    """

    def __init__(self, safety_timeout_seconds: DurationSeconds = 60) -> None:
        # Safety bound only: normal flow is release() by the test. If a test
        # dies without releasing, this keeps the mock handler thread from
        # blocking forever; it sits above the backend's 30s inter-chunk
        # stalled-stream watchdog so that watchdog decides the stream's fate
        # first.
        self._event = threading.Event()
        self._entered = threading.Event()
        self._safety_timeout_seconds = safety_timeout_seconds

    def release(self) -> None:
        """Let the scripted stream resume. Idempotent."""
        self._event.set()

    def wait_for_release(self) -> bool:
        """Block until released. False means the safety timeout elapsed."""
        self._entered.set()
        return self._event.wait(timeout=self._safety_timeout_seconds)

    def wait_until_blocked(self, timeout_seconds: DurationSeconds = 10) -> bool:
        """Wait until the mock response reaches this barrier."""
        return self._entered.wait(timeout=timeout_seconds)


class CompletionGateRegistry:
    """Assign response barriers to matching or next completion requests."""

    def __init__(self) -> None:
        self._by_key: dict[str, ScriptGate] = {}
        self._next: ScriptGate | None = None

    def set(self, key: str, gate: ScriptGate) -> None:
        self._by_key[key] = gate

    def set_next(self, gate: ScriptGate) -> None:
        self._next = gate

    def take(self, body: dict[str, Any]) -> ScriptGate | None:
        if self._next is not None:
            gate, self._next = self._next, None
            return gate
        messages = body.get("messages", [])
        if not _is_message_list(messages):
            return None
        for message in reversed(messages):
            text = json.dumps(message, ensure_ascii=False, sort_keys=True)
            for key, gate in self._by_key.items():
                if key in text:
                    del self._by_key[key]
                    return gate
        return None


ScriptStep = str | float | ScriptGate | ScriptDisconnect


def _is_message_list(value: object) -> TypeGuard[list[Any]]:
    return isinstance(value, list)

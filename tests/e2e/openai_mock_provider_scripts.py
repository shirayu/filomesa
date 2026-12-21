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


class ScriptRegistry:
    """Select deterministic stream responses by request content or response format."""

    def __init__(self) -> None:
        self._message_scripts: dict[str, list[ScriptStep]] = {}
        self._response_format_scripts: dict[str, list[ScriptStep]] = {}

    def clear(self) -> None:
        self._message_scripts.clear()
        self._response_format_scripts.clear()

    def __len__(self) -> int:
        return len(self._message_scripts) + len(self._response_format_scripts)

    def set_for_message(
        self,
        key: str,
        chunks: list[str | float | ScriptGate | ScriptDisconnect],
        delay_seconds: float = 0.0,
    ) -> None:
        self._message_scripts[key] = self._with_delays(chunks, delay_seconds)

    def set_for_response_format(
        self,
        response_format: dict[str, Any],
        chunks: list[str | float | ScriptGate | ScriptDisconnect],
        delay_seconds: float = 0.0,
    ) -> None:
        self._response_format_scripts[json.dumps(response_format, sort_keys=True)] = self._with_delays(
            chunks, delay_seconds
        )

    def select(self, body: dict[str, Any]) -> list[ScriptStep]:
        response_format = body.get("response_format")
        if isinstance(response_format, dict):
            scripted = self._response_format_scripts.get(json.dumps(response_format, sort_keys=True))
            if scripted is not None:
                return scripted
        messages = body.get("messages", [])
        if not _is_message_list(messages):
            return ["E2E mock response."]
        registered_scripts = list(self._message_scripts.items())
        for message in reversed(messages):
            message_text = json.dumps(message, ensure_ascii=False, sort_keys=True)
            matching_scripts = [
                (len(key), registration_index, steps)
                for registration_index, (key, steps) in enumerate(registered_scripts)
                if key in message_text
            ]
            if matching_scripts:
                _, _, steps = max(matching_scripts, key=lambda match: (match[0], match[1]))
                return steps
        return ["E2E mock response."]

    @staticmethod
    def _with_delays(
        chunks: list[str | float | ScriptGate | ScriptDisconnect], delay_seconds: float
    ) -> list[ScriptStep]:
        steps: list[ScriptStep] = []
        for chunk in chunks:
            steps.append(chunk)
            if isinstance(chunk, str) and delay_seconds > 0:
                steps.append(delay_seconds)
        return steps


def _is_message_list(value: object) -> TypeGuard[list[Any]]:
    return isinstance(value, list)

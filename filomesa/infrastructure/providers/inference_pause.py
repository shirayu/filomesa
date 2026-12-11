"""Observed upstream inference-pause state for one llama-swap provider.

The app only observes the pause; the upstream owns it. The state is deliberately
three-valued so a lost connection never keeps reporting a stale pause.
"""

from __future__ import annotations

from enum import StrEnum

from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.infrastructure.providers.model_status_events import (
    CatalogIdentity,
    ParsedModelStatus,
    parse_model_status_line,
    parse_pause_changed_line,
)


class InferencePauseState(StrEnum):
    """Pause state as last confirmed by the upstream event stream."""

    PAUSED = "paused"
    ACTIVE = "active"
    UNKNOWN = "unknown"


class InferencePauseTracker:
    """Tracks the confirmed pause value and the local models it applies to.

    A connection starts ACTIVE: upstreams older than the pause feature never send
    ``pauseChanged``. A transport failure returns to UNKNOWN until the next
    connection confirms a value. Peer models are never paused locally, so the
    pause applies only to IDs reported by local ``modelStatus`` entries.
    """

    def __init__(self) -> None:
        self._state = InferencePauseState.UNKNOWN
        self._local_model_ids: frozenset[ProviderModelId] = frozenset()

    @property
    def state(self) -> InferencePauseState:
        return self._state

    def connection_established(self) -> None:
        self._state = InferencePauseState.ACTIVE
        self._local_model_ids = frozenset()

    def connection_lost(self) -> None:
        self._state = InferencePauseState.UNKNOWN
        self._local_model_ids = frozenset()

    def observe_paused(self, paused: bool) -> None:
        self._state = InferencePauseState.PAUSED if paused else InferencePauseState.ACTIVE

    def observe_local_models(self, local_model_ids: frozenset[ProviderModelId]) -> None:
        self._local_model_ids = local_model_ids

    def paused_model_ids(self) -> list[ProviderModelId]:
        if self._state is not InferencePauseState.PAUSED:
            return []
        return sorted(self._local_model_ids)

    def is_model_paused(self, provider_model_id: ProviderModelId) -> bool:
        return self._state is InferencePauseState.PAUSED and provider_model_id in self._local_model_ids

    def snapshot(self, parsed: ParsedModelStatus, *, refresh_required: bool) -> ModelStatusSnapshot:
        """Build the provider snapshot for a parsed status frame under the current pause state."""
        return ModelStatusSnapshot(
            ready_model_ids=parsed.ready_model_ids,
            loading_models=parsed.loading_models,
            paused_model_ids=self.paused_model_ids(),
            catalog_refresh_required=refresh_required,
        )


class StatusFeed:
    """Turns the lines of one SSE connection into provider snapshots.

    A ``pauseChanged`` event re-publishes the latest status frame with the new pause
    value and no refresh obligation; before the first status frame there is nothing to
    re-publish, so the value rides on that first frame.
    """

    def __init__(self, pause: InferencePauseTracker) -> None:
        self._pause = pause
        self._previous_identity: CatalogIdentity | None = None
        self._last_status: ParsedModelStatus | None = None

    def accept(self, line: str) -> ModelStatusSnapshot | None:
        parsed = parse_model_status_line(line)
        if parsed is not None:
            refresh_required = parsed.identity != self._previous_identity
            self._previous_identity = parsed.identity
            self._last_status = parsed
            self._pause.observe_local_models(parsed.local_model_ids)
            return self._pause.snapshot(parsed, refresh_required=refresh_required)
        paused = parse_pause_changed_line(line)
        if paused is None:
            return None
        self._pause.observe_paused(paused)
        if self._last_status is None:
            return None
        return self._pause.snapshot(self._last_status, refresh_required=False)

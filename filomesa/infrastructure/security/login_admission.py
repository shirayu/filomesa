"""Bounded in-process admission state for password login attempts."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from threading import Lock
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict

from filomesa.domain.constants import LoginAdmissionSettings
from filomesa.domain.services.login_admission import (
    LoginAdmissionDecision,
    LoginAdmissionInterface,
    LoginAttemptCompletion,
    LoginAttemptOutcome,
    LoginAttemptReservation,
)


class _Entry(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    failures: int = 0
    next_attempt_at: float = 0.0
    last_failure_at: float | None = None
    active_nonce: UUID | None = None


class InProcessLoginAdmission(LoginAdmissionInterface):
    """Atomic, bounded username reservations and failure penalties for one process."""

    def __init__(
        self,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_entries: int = LoginAdmissionSettings.MAX_TRACKED_NAMES,
        retention_seconds: float = LoginAdmissionSettings.FAILURE_RETENTION_SECONDS,
    ) -> None:
        self._clock = clock
        self._max_entries = max_entries
        self._retention_seconds = retention_seconds
        self._entries: dict[str, _Entry] = {}
        self._lock = Lock()

    def reserve(self, username: str) -> LoginAdmissionDecision:
        now = self._clock()
        with self._lock:
            self._expire_idle_entries(now)
            entry = self._entries.get(username)
            if entry is not None:
                if entry.active_nonce is not None:
                    return LoginAdmissionDecision(reservation=None, retry_after_seconds=1)
                if now < entry.next_attempt_at:
                    return LoginAdmissionDecision(
                        reservation=None,
                        retry_after_seconds=max(1, math.ceil(entry.next_attempt_at - now)),
                    )
            elif len(self._entries) >= self._max_entries:
                return LoginAdmissionDecision(reservation=None, retry_after_seconds=1)
            else:
                entry = _Entry()
                self._entries[username] = entry

            nonce = uuid4()
            entry.active_nonce = nonce
            return LoginAdmissionDecision(reservation=LoginAttemptReservation(username=username, nonce=nonce))

    def complete(self, completion: LoginAttemptCompletion) -> None:
        now = self._clock()
        with self._lock:
            entry = self._entries.get(completion.reservation.username)
            if entry is None or entry.active_nonce != completion.reservation.nonce:
                return
            entry.active_nonce = None
            if completion.outcome is LoginAttemptOutcome.SUCCESS:
                del self._entries[completion.reservation.username]
                return
            if completion.outcome is LoginAttemptOutcome.CREDENTIAL_FAILURE:
                entry.failures += 1
                entry.last_failure_at = now
                entry.next_attempt_at = now + self._delay_after(entry.failures)
            elif entry.failures == 0:
                del self._entries[completion.reservation.username]

    def _expire_idle_entries(self, now: float) -> None:
        expired = [
            username
            for username, entry in self._entries.items()
            if entry.active_nonce is None
            and entry.last_failure_at is not None
            and now >= entry.last_failure_at + self._retention_seconds
        ]
        for username in expired:
            del self._entries[username]

    @staticmethod
    def _delay_after(failures: int) -> int:
        if failures <= LoginAdmissionSettings.ZERO_DELAY_FAILURES:
            return 0
        if failures <= LoginAdmissionSettings.EXPONENTIAL_BACKOFF_LAST_FAILURE:
            return 2 ** (failures - LoginAdmissionSettings.ZERO_DELAY_FAILURES - 1)
        return LoginAdmissionSettings.MAX_BACKOFF_SECONDS

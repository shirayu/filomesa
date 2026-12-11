"""Domain port and typed contracts for local-password login admission."""

from enum import StrEnum
from typing import Protocol, runtime_checkable
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class LoginAttemptOutcome(StrEnum):
    """How an admitted login attempt completed."""

    CREDENTIAL_FAILURE = "credential_failure"
    SUCCESS = "success"
    ABANDONED = "abandoned"


class LoginAttemptReservation(BaseModel):
    """Opaque identity for one active username attempt."""

    model_config = ConfigDict(frozen=True)

    username: str
    nonce: UUID


class LoginAdmissionDecision(BaseModel):
    """Admission result; a reservation exists only for an accepted attempt."""

    model_config = ConfigDict(frozen=True)

    reservation: LoginAttemptReservation | None
    retry_after_seconds: int | None = Field(default=None, ge=1)


class LoginAttemptCompletion(BaseModel):
    """Outcome used to release and update an admitted attempt."""

    model_config = ConfigDict(frozen=True)

    reservation: LoginAttemptReservation
    outcome: LoginAttemptOutcome


@runtime_checkable
class LoginAdmissionInterface(Protocol):
    """Atomic, process-local admission port for submitted usernames."""

    def reserve(self, username: str) -> LoginAdmissionDecision:
        """Reserve an eligible username or return a retry delay."""
        ...  # pragma: no cover

    def complete(self, completion: LoginAttemptCompletion) -> None:
        """Complete only the currently matching reservation."""
        ...  # pragma: no cover

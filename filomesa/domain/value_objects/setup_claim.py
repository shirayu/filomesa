"""Durable one-time setup claim lifecycle values."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.identifiers import EpochTokenDigest, SetupClaimGeneration

SETUP_CLAIM_TOKEN_TTL_SECONDS = 15 * 60
SETUP_CLAIM_MAX_FAILED_ATTEMPTS = 5
SETUP_CLAIM_TOKEN_ENTROPY_BYTES = 16
SETUP_CLAIM_TOKEN_LENGTH = 22


class SetupClaimStatus(StrEnum):
    """Closed lifecycle vocabulary for one setup claim generation."""

    ACTIVE = "ACTIVE"
    CONSUMED = "CONSUMED"
    SUPERSEDED = "SUPERSEDED"


class SetupClaimRejectionReason(StrEnum):
    """Closed internal rejection vocabulary for secret-free structured logging.

    Every member maps to the same public SetupErrorCode.CLAIM_REJECTED; this
    vocabulary exists only for operator-facing diagnostics that never leave
    the process log.
    """

    NOT_FOUND = "not-found"
    EXPIRED = "expired"
    CONSUMED = "consumed"
    SUPERSEDED = "superseded"
    ATTEMPTS_EXHAUSTED = "attempts-exhausted"
    TOKEN_MISMATCH = "token-mismatch"
    INSTALLATION_NOT_PENDING = "installation-not-pending"


class SetupClaimState(BaseModel):
    """Persisted setup claim state without infrastructure details."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    generation: SetupClaimGeneration
    token_digest: EpochTokenDigest
    status: SetupClaimStatus
    failed_attempts: int = Field(ge=0)
    issued_at: datetime
    expires_at: datetime
    consumed_at: datetime | None = None


__all__ = [
    "SETUP_CLAIM_MAX_FAILED_ATTEMPTS",
    "SETUP_CLAIM_TOKEN_ENTROPY_BYTES",
    "SETUP_CLAIM_TOKEN_LENGTH",
    "SETUP_CLAIM_TOKEN_TTL_SECONDS",
    "SetupClaimRejectionReason",
    "SetupClaimState",
    "SetupClaimStatus",
]

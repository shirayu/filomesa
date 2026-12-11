"""Atomic setup completion repository contract."""

from enum import StrEnum
from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.identifiers import EpochTokenDigest, SetupClaimGeneration, UserId


class SetupCompletionOutcome(StrEnum):
    """Closed result vocabulary returned by the database completion entrypoint."""

    OK = "ok"
    CLAIM_REJECTED = "claim-rejected"
    INSTALLATION_NOT_PENDING = "installation-not-pending"


@runtime_checkable
class SetupCompletionRepositoryInterface(Protocol):
    """Admit and complete the database-owned one-shot setup claim."""

    async def admit(
        self,
        *,
        expected_generation: SetupClaimGeneration,
        token_digest: EpochTokenDigest,
    ) -> SetupCompletionOutcome:
        """Check a claim before password hashing and persist any failed attempt."""
        ...  # pragma: no cover

    async def complete(
        self,
        *,
        expected_generation: SetupClaimGeneration,
        token_digest: EpochTokenDigest,
        user_id: UserId,
        admin_username: str,
        admin_email: str | None,
        admin_password_hash: str,
    ) -> SetupCompletionOutcome:
        """Return the closed outcome of the atomic claim/admin/installation transition."""
        ...  # pragma: no cover


__all__ = ["SetupCompletionOutcome", "SetupCompletionRepositoryInterface"]

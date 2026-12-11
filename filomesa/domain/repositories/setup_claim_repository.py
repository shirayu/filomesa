"""One-time setup claim lifecycle repository contract."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.identifiers import EpochTokenDigest, SetupClaimGeneration
from filomesa.domain.value_objects.setup_claim import SetupClaimState


@runtime_checkable
class SetupClaimIssuerRepositoryInterface(Protocol):
    """Issue a new claim generation, superseding any previously active one."""

    async def issue(
        self,
        *,
        token_digest: EpochTokenDigest,
        issued_at: datetime,
        expires_at: datetime,
    ) -> SetupClaimGeneration | None:
        """Return the new generation, or None when installation is not PENDING."""
        ...  # pragma: no cover


@runtime_checkable
class SetupClaimStatusRepositoryInterface(Protocol):
    """Read the active claim generation without exposing digest or attempt count."""

    async def get_active(self) -> SetupClaimState | None:
        """Return the active claim generation, or None when there is not one."""
        ...  # pragma: no cover


__all__ = [
    "SetupClaimIssuerRepositoryInterface",
    "SetupClaimStatusRepositoryInterface",
]

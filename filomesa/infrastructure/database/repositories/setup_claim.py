"""PostgreSQL adapter for the singleton setup claim state."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.repositories.setup_claim_repository import (
    SetupClaimIssuerRepositoryInterface,
    SetupClaimStatusRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import EpochTokenDigest, SetupClaimGeneration
from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.domain.value_objects.setup_claim import SetupClaimState, SetupClaimStatus
from filomesa.infrastructure.database.config_models import InstallationStateModel, SetupClaimModel


class SetupClaimRepositoryImpl(
    SetupClaimIssuerRepositoryInterface,
    SetupClaimStatusRepositoryInterface,
):
    """Persist setup claim lifecycle transitions in the caller's session."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def issue(
        self,
        *,
        token_digest: EpochTokenDigest,
        issued_at: datetime,
        expires_at: datetime,
    ) -> SetupClaimGeneration | None:
        """Supersede any existing row and issue generation 1, or increment it."""
        installation_result = await self._session.execute(
            select(InstallationStateModel)
            .where(InstallationStateModel.id == 1)  # pyright: ignore[reportArgumentType]  # SQLModel column typing is incomplete
            .with_for_update()
        )
        installation = installation_result.scalar_one_or_none()
        if installation is None or InstallationStatus(installation.status) is not InstallationStatus.PENDING:
            return None

        existing_result = await self._session.execute(
            select(SetupClaimModel)
            .where(SetupClaimModel.id == 1)  # pyright: ignore[reportArgumentType]  # SQLModel column typing is incomplete
            .with_for_update()
        )
        existing = existing_result.scalar_one_or_none()
        next_generation = 1 if existing is None else existing.generation + 1

        if existing is None:
            self._session.add(
                SetupClaimModel(
                    id=1,
                    generation=next_generation,
                    token_digest=token_digest,
                    status=SetupClaimStatus.ACTIVE,
                    failed_attempts=0,
                    issued_at=issued_at,
                    expires_at=expires_at,
                    consumed_at=None,
                )
            )
        else:
            existing.generation = next_generation
            existing.token_digest = token_digest
            existing.status = SetupClaimStatus.ACTIVE
            existing.failed_attempts = 0
            existing.issued_at = issued_at
            existing.expires_at = expires_at
            existing.consumed_at = None
            self._session.add(existing)
        return next_generation

    async def get_active(self) -> SetupClaimState | None:
        """Read the current claim row regardless of status."""
        result = await self._session.execute(
            select(SetupClaimModel).where(SetupClaimModel.id == 1)  # pyright: ignore[reportArgumentType]  # SQLModel column typing is incomplete
        )
        model = result.scalar_one_or_none()
        if model is None:
            return None
        return SetupClaimState(
            generation=model.generation,
            token_digest=model.token_digest,
            status=model.status,
            failed_attempts=model.failed_attempts,
            issued_at=model.issued_at,
            expires_at=model.expires_at,
            consumed_at=model.consumed_at,
        )


__all__ = ["SetupClaimRepositoryImpl"]

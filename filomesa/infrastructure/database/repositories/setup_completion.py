"""Runtime-callable adapter for the one-shot setup completion entrypoint."""

from __future__ import annotations

from typing import cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.setup_completion_repository import (
    SetupCompletionOutcome,
    SetupCompletionRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import EpochTokenDigest, SetupClaimGeneration, UserId
from filomesa.infrastructure.database.current_setup_artifacts import (
    SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION,
    SETUP_COMPLETE_ENTRYPOINT_FUNCTION,
)


class SetupCompletionRepositoryImpl(SetupCompletionRepositoryInterface):
    """Call the SECURITY DEFINER function that owns the atomic completion."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def admit(
        self,
        *,
        expected_generation: SetupClaimGeneration,
        token_digest: EpochTokenDigest,
    ) -> SetupCompletionOutcome:
        """Check claim state and record mismatches in the caller's transaction."""
        # lint: raw-sql-exempt - PostgreSQL SECURITY DEFINER function owns claim admission and failure accounting.
        result = await self._session.execute(
            text(f"SELECT {SETUP_CLAIM_ADMISSION_ENTRYPOINT_FUNCTION}(:generation, :digest)"),
            {"generation": expected_generation, "digest": token_digest},
        )
        return SetupCompletionOutcome(cast(str, result.scalar_one()))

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
        placeholders = ", ".join(f":{name}" for name in _PARAM_ORDER)
        # lint: raw-sql-exempt - PostgreSQL SECURITY DEFINER function owns atomic first-admin setup.
        result = await self._session.execute(
            text(f"SELECT {SETUP_COMPLETE_ENTRYPOINT_FUNCTION}({placeholders})"),
            {
                "p_expected_generation": expected_generation,
                "p_token_digest": token_digest,
                "p_admin_username": admin_username,
                "p_admin_email": admin_email,
                "p_admin_password_hash": admin_password_hash,
                "p_new_user_id": str(user_id),
            },
        )
        return SetupCompletionOutcome(cast(str, result.scalar_one()))


_PARAM_ORDER = (
    "p_expected_generation",
    "p_token_digest",
    "p_admin_username",
    "p_admin_email",
    "p_admin_password_hash",
    "p_new_user_id",
)


__all__ = ["SetupCompletionRepositoryImpl"]

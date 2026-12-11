"""Operator-only setup claim issuance use case."""

import base64
import hashlib
import secrets
from datetime import timedelta

from pydantic import SecretStr

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import SetupClaimGeneration
from filomesa.domain.value_objects.setup_claim import (
    SETUP_CLAIM_TOKEN_ENTROPY_BYTES,
    SETUP_CLAIM_TOKEN_TTL_SECONDS,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class IssueSetupClaimUseCaseRequest(UseCaseRequest):
    """Empty request; the issuer is the Docker operator invoking the CLI."""


class IssueSetupClaimUseCaseResponse(UseCaseResponse):
    """Plain claim material returned once to the issuing terminal only."""

    generation: SetupClaimGeneration
    token: SecretStr
    expires_at_seconds: int = SETUP_CLAIM_TOKEN_TTL_SECONDS


class IssueSetupClaimUseCase(BaseUseCase[IssueSetupClaimUseCaseRequest, IssueSetupClaimUseCaseResponse]):
    """Issue a new one-time setup claim, superseding any active one.

    The plain token is generated here and never persisted; only its digest
    is written to the database. It is returned once in the response and the
    caller (the CLI command) must print it and immediately discard it.
    """

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        self._uow = unit_of_work

    async def execute(self, request: IssueSetupClaimUseCaseRequest) -> IssueSetupClaimUseCaseResponse:
        async with self._uow:
            token_bytes = secrets.token_bytes(SETUP_CLAIM_TOKEN_ENTROPY_BYTES)
            token = base64.urlsafe_b64encode(token_bytes).rstrip(b"=").decode("ascii")
            token_digest = hashlib.sha256(token.encode("ascii")).hexdigest()

            now = await self._uow.database_clock.get_now()
            expires_at = now + timedelta(seconds=SETUP_CLAIM_TOKEN_TTL_SECONDS)

            generation = await self._uow.setup_claim_issuer.issue(
                token_digest=token_digest,
                issued_at=now,
                expires_at=expires_at,
            )
            if generation is None:
                raise AppException(
                    SetupErrorCode.INSTALLATION_ALREADY_COMPLETE,
                    "Installation is already complete; a setup claim cannot be issued",
                )

            await self._uow.commit()
            return IssueSetupClaimUseCaseResponse(generation=generation, token=SecretStr(token))


__all__ = [
    "IssueSetupClaimUseCase",
    "IssueSetupClaimUseCaseRequest",
    "IssueSetupClaimUseCaseResponse",
]

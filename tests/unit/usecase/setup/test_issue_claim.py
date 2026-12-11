"""Frozen-clock coverage for setup claim issuance."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import EpochTokenDigest, SetupClaimGeneration
from filomesa.domain.value_objects.setup_claim import SETUP_CLAIM_TOKEN_TTL_SECONDS
from filomesa.usecase.setup.issue_claim import IssueSetupClaimUseCase, IssueSetupClaimUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _FakeSetupClaimIssuer:
    def __init__(self, *, next_generation: int | None = 1) -> None:
        self.next_generation = next_generation
        self.calls: list[dict[str, object]] = []

    async def issue(
        self,
        *,
        token_digest: EpochTokenDigest,
        issued_at: datetime,
        expires_at: datetime,
    ) -> SetupClaimGeneration | None:
        self.calls.append({"token_digest": token_digest, "issued_at": issued_at, "expires_at": expires_at})
        return self.next_generation


@pytest.mark.asyncio
async def test_issue_returns_generation_and_never_persisted_plain_token() -> None:
    issuer = _FakeSetupClaimIssuer(next_generation=1)
    uow = StubUnitOfWork(setup_claim_issuer=issuer)
    frozen_now = datetime(2026, 1, 1, tzinfo=UTC)
    uow.freeze_database_clock(frozen_now)

    response = await IssueSetupClaimUseCase(uow).execute(IssueSetupClaimUseCaseRequest())

    assert response.generation == 1
    assert len(response.token.get_secret_value()) > 0
    uow.assert_committed()

    call = issuer.calls[0]
    assert call["issued_at"] == frozen_now
    assert call["expires_at"] == frozen_now + timedelta(seconds=SETUP_CLAIM_TOKEN_TTL_SECONDS)
    assert call["token_digest"] != response.token.get_secret_value()


@pytest.mark.asyncio
async def test_issue_rejects_when_installation_is_not_pending() -> None:
    issuer = _FakeSetupClaimIssuer(next_generation=None)
    uow = StubUnitOfWork(setup_claim_issuer=issuer)

    with pytest.raises(AppException) as exc_info:
        await IssueSetupClaimUseCase(uow).execute(IssueSetupClaimUseCaseRequest())

    assert exc_info.value.error_code is SetupErrorCode.INSTALLATION_ALREADY_COMPLETE
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_each_issued_token_is_cryptographically_distinct() -> None:
    issuer = _FakeSetupClaimIssuer(next_generation=1)
    uow = StubUnitOfWork(setup_claim_issuer=issuer)

    first = await IssueSetupClaimUseCase(uow).execute(IssueSetupClaimUseCaseRequest())
    uow.reset()
    second = await IssueSetupClaimUseCase(uow).execute(IssueSetupClaimUseCaseRequest())

    assert first.token.get_secret_value() != second.token.get_secret_value()
    digests = {call["token_digest"] for call in issuer.calls}
    assert len(digests) == 2

"""Unit coverage for the setup completion use case's validation and outcome mapping."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from filomesa.domain.errors.codes import SetupErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.setup_completion_repository import SetupCompletionOutcome
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.identifiers import EpochTokenDigest, SetupClaimGeneration, UserId
from filomesa.usecase.setup.complete_setup import CompleteSetupUseCase, CompleteSetupUseCaseRequest
from tests.unit.stubs.domain_services import StubPasswordHasher, StubPasswordService
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_STRONG_PASSWORD = "Str0ng-Passw0rd!"


class _FakeSetupCompletion:
    def __init__(self, outcome: SetupCompletionOutcome) -> None:
        self.outcome = outcome
        self.calls: list[dict[str, object]] = []
        self.admission_outcome = SetupCompletionOutcome.OK
        self.admission_calls: list[dict[str, object]] = []

    async def admit(
        self, *, expected_generation: SetupClaimGeneration, token_digest: EpochTokenDigest
    ) -> SetupCompletionOutcome:
        self.admission_calls.append({"expected_generation": expected_generation, "token_digest": token_digest})
        return self.admission_outcome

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
        self.calls.append(
            {
                "expected_generation": expected_generation,
                "token_digest": token_digest,
                "admin_username": admin_username,
            }
        )
        return self.outcome


def _password_service() -> PasswordDomainService:
    return PasswordDomainService(StubPasswordService(), StubPasswordHasher())


def _request(**overrides: object) -> CompleteSetupUseCaseRequest:
    defaults: dict[str, object] = {
        "claim_generation": 1,
        "claim_token": SecretStr("A" * 22),
        "admin_username": "admin",
        "admin_email": None,
        "admin_password": SecretStr(_STRONG_PASSWORD),
    }
    defaults.update(overrides)
    return CompleteSetupUseCaseRequest(**defaults)  # pyright: ignore[reportArgumentType]


@pytest.mark.asyncio
async def test_successful_completion_commits_and_returns_username() -> None:
    completion = _FakeSetupCompletion(SetupCompletionOutcome.OK)
    uow = StubUnitOfWork(setup_completion=completion)

    response = await CompleteSetupUseCase(uow, _password_service()).execute(_request())

    assert response.admin_username == "admin"
    assert len(completion.admission_calls) == 1
    uow.assert_committed()


@pytest.mark.asyncio
async def test_rejected_admission_commits_without_hashing_password() -> None:
    completion = _FakeSetupCompletion(SetupCompletionOutcome.OK)
    completion.admission_outcome = SetupCompletionOutcome.CLAIM_REJECTED

    class _HashMustNotRun:
        async def hash_password(self, password: str) -> str:
            raise AssertionError("Argon2 must not run before claim admission")

        async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
            raise NotImplementedError

    service = PasswordDomainService(StubPasswordService(), _HashMustNotRun())  # pyright: ignore[reportArgumentType]  # Test double deliberately blocks password hashing.
    uow = StubUnitOfWork(setup_completion=completion)

    with pytest.raises(AppException) as exc_info:
        await CompleteSetupUseCase(uow, service).execute(_request())

    assert exc_info.value.error_code is SetupErrorCode.CLAIM_REJECTED
    assert completion.calls == []
    uow.assert_committed()


@pytest.mark.asyncio
async def test_claim_rejected_outcome_still_commits_the_failed_attempt() -> None:
    """The DB-side failed-attempt increment must survive even on rejection."""
    completion = _FakeSetupCompletion(SetupCompletionOutcome.CLAIM_REJECTED)
    uow = StubUnitOfWork(setup_completion=completion)

    with pytest.raises(AppException) as exc_info:
        await CompleteSetupUseCase(uow, _password_service()).execute(_request())

    assert exc_info.value.error_code is SetupErrorCode.CLAIM_REJECTED
    uow.assert_committed()


@pytest.mark.asyncio
async def test_installation_not_pending_outcome_is_rejected() -> None:
    completion = _FakeSetupCompletion(SetupCompletionOutcome.INSTALLATION_NOT_PENDING)
    uow = StubUnitOfWork(setup_completion=completion)

    with pytest.raises(AppException) as exc_info:
        await CompleteSetupUseCase(uow, _password_service()).execute(_request())

    assert exc_info.value.error_code is SetupErrorCode.CLAIM_REJECTED


@pytest.mark.asyncio
async def test_weak_password_is_rejected_before_any_transaction() -> None:
    completion = _FakeSetupCompletion(SetupCompletionOutcome.OK)
    uow = StubUnitOfWork(setup_completion=completion)

    with pytest.raises(AppException) as exc_info:
        await CompleteSetupUseCase(uow, _password_service()).execute(_request(admin_password=SecretStr("weak")))

    assert exc_info.value.error_code is SetupErrorCode.CLAIM_REJECTED
    assert completion.calls == []
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_invalid_username_is_rejected_before_any_transaction() -> None:
    completion = _FakeSetupCompletion(SetupCompletionOutcome.OK)
    uow = StubUnitOfWork(setup_completion=completion)

    with pytest.raises(AppException) as exc_info:
        await CompleteSetupUseCase(uow, _password_service()).execute(_request(admin_username=""))

    assert exc_info.value.error_code is SetupErrorCode.CLAIM_REJECTED
    assert completion.calls == []
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_username_is_normalized_before_reaching_the_completion_repository() -> None:
    completion = _FakeSetupCompletion(SetupCompletionOutcome.OK)
    uow = StubUnitOfWork(setup_completion=completion)

    response = await CompleteSetupUseCase(uow, _password_service()).execute(_request(admin_username="  Admin  "))

    assert response.admin_username == completion.calls[0]["admin_username"]

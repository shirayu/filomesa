"""Tests for operator password reset transaction ownership."""

import pytest

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.operator_password_reset_repository import OperatorPasswordResetOutcome
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.usecase.auth.reset_password import ResetPasswordUseCase, ResetPasswordUseCaseRequest
from tests.unit.conftest import SampleUserFactory
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _FakeHasher:
    async def hash_password(self, password: str) -> str:
        return f"argon2id:{password}"

    async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        return hashed_password == f"argon2id:{plain_password}"


class _FakeOperatorPasswordResetRepository:
    def __init__(self, outcome: OperatorPasswordResetOutcome = OperatorPasswordResetOutcome.OK) -> None:
        self.outcome = outcome
        self.failure: Exception | None = None
        self.calls: list[tuple[str, str]] = []

    async def reset_password(self, *, username: str, password_hash: str) -> OperatorPasswordResetOutcome:
        self.calls.append((username, password_hash))
        if self.failure is not None:
            raise self.failure
        return self.outcome


@pytest.mark.asyncio
async def test_reset_delegates_hashed_credential_to_operator_capability(
    sample_user_factory: SampleUserFactory,
) -> None:
    uow = StubUnitOfWork()
    reset_repository = _FakeOperatorPasswordResetRepository()
    uow.operator_password_reset_stub = reset_repository
    user = sample_user_factory(username="operator_reset")

    usecase = ResetPasswordUseCase(uow, PasswordDomainService(PasswordSecurityService(), _FakeHasher()))
    response = await usecase.execute(
        ResetPasswordUseCaseRequest(username=user.username, new_password="NewPassword456!")
    )

    assert response.username == user.username
    assert reset_repository.calls == [(user.username, "argon2id:NewPassword456!")]
    uow.assert_committed()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "outcome",
    (OperatorPasswordResetOutcome.USER_NOT_FOUND, OperatorPasswordResetOutcome.CREDENTIAL_NOT_FOUND),
)
async def test_reset_missing_user_or_credential_does_not_commit(outcome: OperatorPasswordResetOutcome) -> None:
    uow = StubUnitOfWork()
    reset_repository = _FakeOperatorPasswordResetRepository(outcome)
    uow.operator_password_reset_stub = reset_repository
    usecase = ResetPasswordUseCase(uow, PasswordDomainService(PasswordSecurityService(), _FakeHasher()))

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(ResetPasswordUseCaseRequest(username="missing", new_password="NewPassword456!"))

    assert exc_info.value.error_code == AuthErrorCode.USER_NOT_FOUND
    assert reset_repository.calls == [("missing", "argon2id:NewPassword456!")]
    uow.assert_not_committed()
    assert uow._rolled_back


@pytest.mark.asyncio
async def test_reset_database_failure_rolls_back() -> None:
    uow = StubUnitOfWork()
    reset_repository = _FakeOperatorPasswordResetRepository()
    reset_repository.failure = RuntimeError("reset operation failed")
    uow.operator_password_reset_stub = reset_repository
    usecase = ResetPasswordUseCase(uow, PasswordDomainService(PasswordSecurityService(), _FakeHasher()))

    with pytest.raises(RuntimeError, match="reset operation failed"):
        await usecase.execute(
            ResetPasswordUseCaseRequest(username="credential_missing", new_password="NewPassword456!")
        )

    uow.assert_not_committed()
    assert uow._rolled_back

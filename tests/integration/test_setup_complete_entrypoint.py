"""Real PostgreSQL acceptance coverage for the setup completion SECURITY DEFINER entrypoint.

Unit tests exercise `CompleteSetupUseCase` against a stub repository. This
module instead proves the real, grant-enforced behavior installed by current
database artifact provisioning: the runtime role can complete setup exactly
once through `setup_complete_entrypoint`, concurrent completions leave only
one admin/claim/installation outcome, and the runtime role cannot bypass the
entrypoint with raw DML on either control table.
"""

from __future__ import annotations

import asyncio
import hashlib

import pytest
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.current_setup_artifacts import SETUP_COMPLETE_ENTRYPOINT_FUNCTION
from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork, SqlAlchemyUnitOfWork
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.usecase.setup.complete_setup import (
    CompleteSetupUseCase,
    CompleteSetupUseCaseRequest,
    CompleteSetupUseCaseResponse,
)
from filomesa.usecase.setup.issue_claim import IssueSetupClaimUseCase, IssueSetupClaimUseCaseRequest
from tests.integration.conftest import DatabaseIdentityTestCredentials


def _operator_uow(database_url: str) -> OperatorUnitOfWork:
    db_manager = DatabaseManager(database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return OperatorUnitOfWork(session_factory)


def _runtime_uow(database_url: str) -> SqlAlchemyUnitOfWork:
    db_manager = DatabaseManager(database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return SqlAlchemyUnitOfWork(session_factory)


async def _issue_claim(operator_url: str):
    return await IssueSetupClaimUseCase(_operator_uow(operator_url)).execute(IssueSetupClaimUseCaseRequest())


async def _installation_snapshot(database_url: str) -> tuple[str, int, str | None]:
    engine = create_async_engine(database_url, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            status = (await connection.execute(text("SELECT status FROM installation_state WHERE id = 1"))).scalar_one()
            user_count = (await connection.execute(text("SELECT count(*) FROM users"))).scalar_one()
            admin_role = (await connection.execute(text("SELECT role FROM users LIMIT 1"))).scalar_one_or_none()
            return str(status), int(user_count), None if admin_role is None else str(admin_role)
    finally:
        await engine.dispose()


async def _claim_snapshot(database_url: str) -> tuple[str, int, str]:
    engine = create_async_engine(database_url, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            row = (
                await connection.execute(text("SELECT status, generation, token_digest FROM setup_claims WHERE id = 1"))
            ).one()
            return str(row.status), int(row.generation), str(row.token_digest)
    finally:
        await engine.dispose()


async def _complete_setup(
    runtime_url: str,
    *,
    generation: int,
    token: str,
    username: str,
) -> CompleteSetupUseCaseResponse | None:
    hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:
        password_service = PasswordDomainService(PasswordSecurityService(), hasher)
        use_case = CompleteSetupUseCase(_runtime_uow(runtime_url), password_service)
        try:
            return await use_case.execute(
                CompleteSetupUseCaseRequest(
                    claim_generation=generation,
                    claim_token=SecretStr(token),
                    admin_username=username,
                    admin_email=None,
                    admin_password=SecretStr("Str0ng-Passw0rd!"),
                )
            )
        except Exception:
            return None
    finally:
        hasher.close()


@pytest.mark.asyncio
async def test_concurrent_completion_only_one_wins(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    operator_url = database_identity_test_credentials.operator_url(pending_setup_database_url)
    runtime_url = database_identity_test_credentials.runtime_url(pending_setup_database_url)

    claim = await _issue_claim(operator_url)
    token = claim.token.get_secret_value()

    results = await asyncio.gather(
        _complete_setup(runtime_url, generation=claim.generation, token=token, username="racer-a"),
        _complete_setup(runtime_url, generation=claim.generation, token=token, username="racer-b"),
    )
    successes = [result for result in results if result is not None]
    assert len(successes) == 1

    status, user_count, admin_role = await _installation_snapshot(pending_setup_database_url)
    assert status == "COMPLETED"
    assert user_count == 1
    assert admin_role == "ADMIN"

    engine = create_async_engine(pending_setup_database_url, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            password_hash = await connection.scalar(
                text(
                    "SELECT c.password_hash FROM local_credentials c "
                    "JOIN users u ON u.id = c.user_id WHERE u.username = :username"
                ),
                {"username": successes[0].admin_username},
            )
        assert isinstance(password_hash, str)
        assert PasswordSecurityService.verify_password("Str0ng-Passw0rd!", password_hash)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_claim_issuance_serializes_generation_and_digest(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    operator_url = database_identity_test_credentials.operator_url(pending_setup_database_url)

    results = await asyncio.gather(_issue_claim(operator_url), _issue_claim(operator_url))
    assert sorted(result.generation for result in results) == [1, 2]
    assert results[0].token.get_secret_value() != results[1].token.get_secret_value()

    status, generation, token_digest = await _claim_snapshot(pending_setup_database_url)
    latest_result = next(result for result in results if result.generation == 2)
    assert status == "ACTIVE"
    assert generation == 2
    assert token_digest == hashlib.sha256(latest_result.token.get_secret_value().encode("ascii")).hexdigest()


@pytest.mark.asyncio
async def test_claim_issuer_does_not_reactivate_claim_after_completion_wins(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    operator_url = database_identity_test_credentials.operator_url(pending_setup_database_url)
    claim_before_race = await _issue_claim(operator_url)
    admin_engine = create_async_engine(pending_setup_database_url, hide_parameters=True)
    installation_connection = await admin_engine.connect()
    claim_connection = await admin_engine.connect()
    installation_transaction = await installation_connection.begin()
    claim_transaction = await claim_connection.begin()
    try:
        await installation_connection.execute(text("SELECT id FROM installation_state WHERE id = 1 FOR UPDATE"))
        await installation_connection.execute(
            text("UPDATE installation_state SET status = 'COMPLETED', completed_at = now() WHERE id = 1")
        )
        await claim_connection.execute(text("SELECT id FROM setup_claims WHERE id = 1 FOR UPDATE"))

        issue_task = asyncio.create_task(_issue_claim(operator_url))
        await asyncio.sleep(0.05)  # lint: allow-real-sleep - let claim issuance reach the real DB row lock

        await installation_transaction.commit()
        await claim_transaction.commit()
        with pytest.raises(AppException):
            await asyncio.wait_for(issue_task, timeout=5)
    finally:
        if installation_transaction.is_active:
            await installation_transaction.rollback()
        if claim_transaction.is_active:
            await claim_transaction.rollback()
        await installation_connection.close()
        await claim_connection.close()
        await admin_engine.dispose()

    status, generation, token_digest = await _claim_snapshot(pending_setup_database_url)
    assert status == "ACTIVE"
    assert generation == claim_before_race.generation
    assert token_digest == hashlib.sha256(claim_before_race.token.get_secret_value().encode("ascii")).hexdigest()
    installation_status, user_count, admin_role = await _installation_snapshot(pending_setup_database_url)
    assert installation_status == "COMPLETED"
    assert user_count == 0
    assert admin_role is None


@pytest.mark.asyncio
async def test_wrong_token_is_rejected_and_recorded_as_failed_attempt(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    operator_url = database_identity_test_credentials.operator_url(pending_setup_database_url)
    runtime_url = database_identity_test_credentials.runtime_url(pending_setup_database_url)

    claim = await _issue_claim(operator_url)

    for attempt in range(5):
        result = await _complete_setup(
            runtime_url, generation=claim.generation, token="B" * 22, username=f"attacker-{attempt}"
        )
        assert result is None

    status, user_count, admin_role = await _installation_snapshot(pending_setup_database_url)
    assert status == "PENDING"
    assert user_count == 0
    assert admin_role is None

    engine = create_async_engine(pending_setup_database_url, hide_parameters=True)
    try:
        async with engine.connect() as connection:
            failed_attempts = (
                await connection.execute(text("SELECT failed_attempts FROM setup_claims WHERE id = 1"))
            ).scalar_one()
            assert failed_attempts == 5
    finally:
        await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("rejection", ["expired", "consumed", "generation", "digest"])
async def test_invalid_claim_states_are_rejected_before_password_hashing(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    rejection: str,
) -> None:
    operator_url = database_identity_test_credentials.operator_url(pending_setup_database_url)
    runtime_url = database_identity_test_credentials.runtime_url(pending_setup_database_url)
    claim = await _issue_claim(operator_url)
    token = claim.token.get_secret_value()
    generation = claim.generation

    if rejection in {"expired", "consumed"}:
        engine = create_async_engine(operator_url, hide_parameters=True)
        try:
            async with engine.begin() as connection:
                if rejection == "expired":
                    await connection.execute(
                        text(
                            "UPDATE setup_claims SET expires_at = clock_timestamp() - interval '1 second' WHERE id = 1"
                        )
                    )
                else:
                    await connection.execute(
                        text(
                            "UPDATE setup_claims SET status = 'CONSUMED', consumed_at = clock_timestamp() WHERE id = 1"
                        )
                    )
        finally:
            await engine.dispose()
    elif rejection == "generation":
        generation += 1
    else:
        token = "B" * 22

    class _UnexpectedPasswordHasher:
        async def hash_password(self, password: str) -> str:
            raise AssertionError("password hashing must not run for an invalid setup claim")

        async def verify_password(self, plain_password: str, hashed_password: str) -> bool:
            raise AssertionError("password verification is unused by setup completion")

    use_case = CompleteSetupUseCase(
        _runtime_uow(runtime_url),
        PasswordDomainService(PasswordSecurityService(), _UnexpectedPasswordHasher()),
    )
    with pytest.raises(AppException):
        await use_case.execute(
            CompleteSetupUseCaseRequest(
                claim_generation=generation,
                claim_token=SecretStr(token),
                admin_username="invalid-claim-admin",
                admin_email=None,
                admin_password=SecretStr("Str0ng-Passw0rd!"),
            )
        )

    installation_status, user_count, admin_role = await _installation_snapshot(pending_setup_database_url)
    assert installation_status == "PENDING"
    assert user_count == 0
    assert admin_role is None


@pytest.mark.asyncio
async def test_runtime_role_cannot_bypass_entrypoint_with_raw_dml(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    runtime_url = database_identity_test_credentials.runtime_url(pending_setup_database_url)
    engine = create_async_engine(runtime_url, hide_parameters=True)
    try:
        with pytest.raises(DBAPIError):
            async with engine.begin() as connection:
                await connection.execute(
                    text("UPDATE installation_state SET status = 'COMPLETED', completed_at = now() WHERE id = 1")
                )
    finally:
        await engine.dispose()

    status, _, admin_role = await _installation_snapshot(pending_setup_database_url)
    assert status == "PENDING"
    assert admin_role is None


@pytest.mark.asyncio
async def test_runtime_role_cannot_supply_security_owned_completion_arguments(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    runtime_url = database_identity_test_credentials.runtime_url(pending_setup_database_url)
    engine = create_async_engine(runtime_url, hide_parameters=True)
    try:
        with pytest.raises(DBAPIError):
            async with engine.begin() as connection:
                await connection.execute(
                    text(
                        f"""
                        SELECT {SETUP_COMPLETE_ENTRYPOINT_FUNCTION}(
                            CAST(:generation AS integer),
                            CAST(:digest AS char(64)),
                            CAST(:username AS varchar(64)),
                            CAST(NULL AS text),
                            CAST(:password AS text),
                            CAST(:user_id AS text),
                            CAST(:role AS varchar(16)),
                            CAST('2000-01-01T00:00:00+00:00' AS timestamptz)
                        )
                        """
                    ),
                    {
                        "generation": 1,
                        "digest": "0" * 64,
                        "username": "direct-call",
                        "password": "password-hash",
                        "user_id": "00000000-0000-0000-0000-000000000001",
                        "role": "USER",
                    },
                )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_second_generation_supersedes_first(
    pending_setup_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
) -> None:
    operator_url = database_identity_test_credentials.operator_url(pending_setup_database_url)
    runtime_url = database_identity_test_credentials.runtime_url(pending_setup_database_url)

    first_claim = await _issue_claim(operator_url)
    second_claim = await _issue_claim(operator_url)
    assert second_claim.generation == first_claim.generation + 1

    stale_result = await _complete_setup(
        runtime_url,
        generation=first_claim.generation,
        token=first_claim.token.get_secret_value(),
        username="stale-claim-user",
    )
    assert stale_result is None

    fresh_result = await _complete_setup(
        runtime_url,
        generation=second_claim.generation,
        token=second_claim.token.get_secret_value(),
        username="current-claim-user",
    )
    assert fresh_result is not None

    status, user_count, admin_role = await _installation_snapshot(pending_setup_database_url)
    assert status == "COMPLETED"
    assert user_count == 1
    assert admin_role == "ADMIN"

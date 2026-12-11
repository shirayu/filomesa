"""Tests for PostgreSQL constraint classification at the unit-of-work boundary."""

import uuid
from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import generate_session_id
from filomesa.infrastructure.database.repositories.chat_session_settlement import initialize_session_settlement
from filomesa.infrastructure.database.unit_of_work import (
    OperatorUnitOfWork,
    RuntimeWriteUnitOfWork,
    SqlAlchemyUnitOfWork,
)


class _DriverError(Exception):
    """Minimal DBAPI-like exception exposing PostgreSQL SQLSTATE attributes."""

    def __init__(
        self, *, sqlstate: str | None = None, pgcode: str | None = None, constraint_name: str | None = None
    ) -> None:
        super().__init__("driver failure")
        self.sqlstate = sqlstate
        self.pgcode = pgcode
        self.constraint_name = constraint_name


def _make_session_factory(session: AsyncSession) -> Callable[[], AsyncSession]:
    def _factory() -> AsyncSession:
        return session

    return _factory


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "driver_error",
    [
        _DriverError(sqlstate="23503"),
        _DriverError(pgcode="23503"),
    ],
)
async def test_classifies_postgres_foreign_key_integrity_errors(driver_error: _DriverError) -> None:
    """Foreign-key SQLSTATEs become safe application errors at commit."""
    session = AsyncMock(spec=AsyncSession)
    integrity_error = IntegrityError(
        "INSERT INTO chat_messages (content) VALUES (:secret)",
        {"secret": "sensitive-value"},
        driver_error,
    )
    session.commit.side_effect = integrity_error
    uow = SqlAlchemyUnitOfWork(_make_session_factory(session))

    with pytest.raises(AppException) as exc_info:
        async with uow:
            await uow.commit()

    assert exc_info.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION
    assert exc_info.value.message == "Database constraint violation"
    assert "sensitive-value" not in str(exc_info.value)
    assert exc_info.value.__cause__ is integrity_error
    session.rollback.assert_awaited_once()
    session.close.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "driver_error",
    [
        _DriverError(sqlstate="23505"),
        _DriverError(),
    ],
)
async def test_reraises_non_foreign_key_integrity_errors(driver_error: _DriverError) -> None:
    """Only SQLSTATE 23503 is classified; other integrity errors retain identity."""
    session = AsyncMock(spec=AsyncSession)
    integrity_error = IntegrityError("duplicate", {}, driver_error)
    session.commit.side_effect = integrity_error
    uow = SqlAlchemyUnitOfWork(_make_session_factory(session))

    with pytest.raises(IntegrityError) as exc_info:
        async with uow:
            await uow.commit()

    assert exc_info.value is integrity_error
    session.rollback.assert_awaited_once()
    session.close.assert_awaited_once()


def test_production_unit_of_work_subclasses_share_commit_classifier() -> None:
    """Capability-specific UoWs inherit the common commit boundary."""
    assert RuntimeWriteUnitOfWork.commit is SqlAlchemyUnitOfWork.commit
    assert OperatorUnitOfWork.commit is SqlAlchemyUnitOfWork.commit


@pytest.mark.asyncio
async def test_classifies_chat_session_import_source_hash_unique_violation() -> None:
    """A concurrent duplicate-import race that reaches the DB is still classified at commit."""
    session = AsyncMock(spec=AsyncSession)
    driver_error = _DriverError(sqlstate="23505", constraint_name="uq_chat_sessions_user_import_source_hash")
    integrity_error = IntegrityError("INSERT INTO chat_sessions ...", {}, driver_error)
    session.commit.side_effect = integrity_error
    uow = SqlAlchemyUnitOfWork(_make_session_factory(session))

    with pytest.raises(AppException) as exc_info:
        async with uow:
            await uow.commit()

    assert exc_info.value.error_code == DatabaseErrorCode.UNIQUE_CONSTRAINT_VIOLATION
    assert exc_info.value.__cause__ is integrity_error


@pytest.mark.asyncio
async def test_classifies_chat_session_import_source_hash_unique_violation_at_settlement_flush() -> None:
    """A duplicate import raised by session creation's early flush gets the same safe code."""
    session = AsyncMock(spec=AsyncSession)
    driver_error = _DriverError(sqlstate="23505", constraint_name="uq_chat_sessions_user_import_source_hash")
    integrity_error = IntegrityError("INSERT INTO chat_sessions ...", {}, driver_error)
    session.flush.side_effect = integrity_error
    chat_session = ChatSession.create(session_id=generate_session_id(), user_id=uuid.uuid4())

    with pytest.raises(AppException) as exc_info:
        await initialize_session_settlement(session, chat_session)

    assert exc_info.value.error_code == DatabaseErrorCode.UNIQUE_CONSTRAINT_VIOLATION
    assert exc_info.value.__cause__ is integrity_error


@pytest.mark.asyncio
async def test_classifies_foreign_key_violation_at_settlement_flush() -> None:
    session = AsyncMock(spec=AsyncSession)
    integrity_error = IntegrityError("INSERT INTO chat_sessions ...", {}, _DriverError(sqlstate="23503"))
    session.flush.side_effect = integrity_error
    chat_session = ChatSession.create(session_id=generate_session_id(), user_id=uuid.uuid4())

    with pytest.raises(AppException) as exc_info:
        await initialize_session_settlement(session, chat_session)

    assert exc_info.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION
    assert exc_info.value.__cause__ is integrity_error


@pytest.mark.asyncio
async def test_reraises_unrelated_unique_violation_at_settlement_flush() -> None:
    session = AsyncMock(spec=AsyncSession)
    integrity_error = IntegrityError(
        "INSERT INTO chat_sessions ...",
        {},
        _DriverError(sqlstate="23505", constraint_name="uq_another_constraint"),
    )
    session.flush.side_effect = integrity_error
    chat_session = ChatSession.create(session_id=generate_session_id(), user_id=uuid.uuid4())

    with pytest.raises(IntegrityError) as exc_info:
        await initialize_session_settlement(session, chat_session)

    assert exc_info.value is integrity_error


@pytest.mark.asyncio
async def test_foreign_key_violation_in_same_transaction_as_import_is_not_classified_as_unique() -> None:
    """A FK violation during an import-shaped write stays CONSTRAINT_VIOLATION, not the unique code.

    Regression for a rev2 review finding: the usecase-level converter only reacts to
    UNIQUE_CONSTRAINT_VIOLATION, so a FK failure (e.g. a raced deletion of the importing
    user) must not be classified the same way as the duplicate-archive unique violation.
    """
    session = AsyncMock(spec=AsyncSession)
    driver_error = _DriverError(sqlstate="23503")
    integrity_error = IntegrityError("INSERT INTO chat_sessions ...", {}, driver_error)
    session.commit.side_effect = integrity_error
    uow = SqlAlchemyUnitOfWork(_make_session_factory(session))

    with pytest.raises(AppException) as exc_info:
        async with uow:
            await uow.commit()

    assert exc_info.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION


@pytest.mark.asyncio
async def test_reraises_unique_violations_on_other_constraints() -> None:
    """Unique violations on constraints outside the classified allowlist retain identity."""
    session = AsyncMock(spec=AsyncSession)
    driver_error = _DriverError(sqlstate="23505", constraint_name="uq_media_assets_storage_key")
    integrity_error = IntegrityError("INSERT INTO media_assets ...", {}, driver_error)
    session.commit.side_effect = integrity_error
    uow = SqlAlchemyUnitOfWork(_make_session_factory(session))

    with pytest.raises(IntegrityError) as exc_info:
        async with uow:
            await uow.commit()

    assert exc_info.value is integrity_error

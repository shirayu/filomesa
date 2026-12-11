"""Regression tests for framework fixture boundary validation."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy import text
from sqlalchemy.engine import Result
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from tests.factories.framework_values import (
    AsyncConnectionStub,
    AsyncSessionStub,
    validate_async_connection,
    validate_async_session,
)


class _ValidNestedTransaction:
    async def __aenter__(self) -> object:
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        del exc_type, exc, traceback
        return False


class _ValidSessionDouble(AsyncSessionStub):
    def __init__(self, result: object) -> None:
        self.execute = AsyncMock(return_value=result)
        self.begin_nested = Mock(return_value=_ValidNestedTransaction())


class _ValidConnectionDouble(AsyncConnectionStub):
    def __init__(self, result: object) -> None:
        self.execute = AsyncMock(return_value=result)


def test_validate_async_session_requires_an_async_execute_surface() -> None:
    session = _ValidSessionDouble(Mock(spec=Result))
    validated = validate_async_session(session)

    assert validated is not session
    assert not isinstance(validated, AsyncSession)
    assert not hasattr(validated, "commit")


def test_validate_async_session_rejects_a_sync_execute() -> None:
    session = _ValidSessionDouble(Mock(spec=Result))

    def sync_execute(*_args: object, **_kwargs: object) -> object:
        return Mock(spec=Result)

    session.execute = sync_execute  # pyright: ignore[reportAttributeAccessIssue]  # mutation replaces the async surface.

    with pytest.raises(TypeError, match="async callable"):
        validate_async_session(session)


def test_validate_async_session_rejects_a_missing_transaction_method() -> None:
    session = _ValidSessionDouble(Mock(spec=Result))
    del session.begin_nested

    with pytest.raises(TypeError, match="begin_nested"):
        validate_async_session(session)


def test_validate_async_session_rejects_a_wrong_transaction_shape() -> None:
    session = _ValidSessionDouble(Mock(spec=Result))
    session.begin_nested = Mock(return_value=object())

    validated = validate_async_session(session)

    with pytest.raises(TypeError, match="async context manager"):
        validated.begin_nested()


@pytest.mark.asyncio
async def test_validate_async_session_rejects_a_non_framework_result() -> None:
    session = _ValidSessionDouble(object())
    validated = validate_async_session(session)

    with pytest.raises(TypeError, match="sqlalchemy.engine.Result"):
        await validated.execute(text("SELECT 1"))


@pytest.mark.asyncio
async def test_validate_async_session_accepts_a_framework_result() -> None:
    result = Mock(spec=Result)
    session = _ValidSessionDouble(result)
    validated = validate_async_session(session)

    assert await validated.execute(text("SELECT 1")) is result


def test_validate_async_connection_rejects_a_sync_execute() -> None:
    connection = _ValidConnectionDouble(Mock(spec=Result))

    def sync_execute(*_args: object, **_kwargs: object) -> object:
        return Mock(spec=Result)

    connection.execute = sync_execute  # pyright: ignore[reportAttributeAccessIssue]  # mutation replaces the async surface.

    with pytest.raises(TypeError, match="async callable"):
        validate_async_connection(connection)


@pytest.mark.asyncio
async def test_validate_async_connection_rejects_a_non_framework_result() -> None:
    connection = _ValidConnectionDouble(object())
    validated = validate_async_connection(connection)

    with pytest.raises(TypeError, match="sqlalchemy.engine.Result"):
        await validated.execute(text("SELECT 1"))


@pytest.mark.asyncio
async def test_validate_async_connection_accepts_a_framework_result() -> None:
    result = Mock(spec=Result)
    connection = _ValidConnectionDouble(result)
    validated = validate_async_connection(connection)

    assert not isinstance(validated, AsyncConnection)
    assert await validated.execute(text("SELECT 1")) is result

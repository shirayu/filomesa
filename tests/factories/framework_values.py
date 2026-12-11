"""Runtime-validated framework values used by backend tests."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any, Protocol, TypeGuard
from unittest.mock import AsyncMock

import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.engine import Result
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession


class AsyncSessionStub:
    """Marker base for focused session doubles."""


class AsyncConnectionStub:
    """Marker base for focused connection doubles."""


class AsyncNestedTransactionFixture(Protocol):
    """The nested transaction surface owned by session fixtures."""

    async def __aenter__(self) -> object: ...  # pragma: no cover

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> bool | None: ...  # pragma: no cover


class AsyncSessionFixture(Protocol):
    """The narrow session surface used by database test boundaries."""

    async def execute(
        self, statement: object, params: object = None, **kwargs: object
    ) -> Result[Any]: ...  # pragma: no cover

    def begin_nested(self) -> AsyncNestedTransactionFixture: ...  # pragma: no cover


class AsyncConnectionFixture(Protocol):
    """The narrow connection surface used by database test boundaries."""

    async def execute(
        self, statement: object, parameters: object = None, **kwargs: object
    ) -> Result[Any]: ...  # pragma: no cover


class S3HeadObjectFixture(BaseModel):
    """Strict result contract for the S3 head-object metadata used by tests."""

    model_config = ConfigDict(extra="allow", strict=True)

    content_type: str = Field(alias="ContentType")


class _AsyncExecuteDelegate(Protocol):
    def execute(self, *args: object, **kwargs: object) -> Awaitable[object]: ...  # pragma: no cover


class _AsyncSessionDelegate(_AsyncExecuteDelegate, Protocol):
    def begin_nested(self) -> object: ...  # pragma: no cover


def make_http_test_client(app: FastAPI, *, base_url: str | None = None, same_origin: bool = False) -> httpx2.Client:
    """Expose FastAPI's test client through its typed HTTP client contract.

    ``same_origin`` makes every request carry its own origin as ``Origin``, like a browser page of this app.
    """
    resolved_base_url = base_url or "http://testserver"
    headers = {"Origin": resolved_base_url} if same_origin else None
    return TestClient(app, base_url=resolved_base_url, headers=headers)


def validate_s3_head_object(value: object) -> S3HeadObjectFixture:
    """Validate the strict metadata surface consumed from an S3 head-object response."""
    return S3HeadObjectFixture.model_validate(value)


def validate_async_session(value: object) -> AsyncSessionFixture:
    """Validate and expose only the session fixture surface owned by this boundary."""
    if isinstance(value, AsyncSession):
        return value  # pyright: ignore[reportReturnType]  # trusted framework values are exposed through the narrow fixture contract.
    delegate = _validate_session_delegate(value)
    return _ValidatedAsyncSession(delegate)


def validate_async_connection(value: object) -> AsyncConnectionFixture:
    """Validate and expose only the connection fixture surface owned by this boundary."""
    if isinstance(value, AsyncConnection):
        return value  # pyright: ignore[reportReturnType]  # trusted framework values are exposed through the narrow fixture contract.
    delegate = _validate_execute_delegate(value)
    return _ValidatedAsyncConnection(delegate)


def make_validated_async_session(value: object) -> AsyncSession:
    """Expose a validated focused session double at a concrete repository boundary."""
    validated = validate_async_session(value)
    session: AsyncSession = AsyncMock(spec=AsyncSession)
    session.execute.side_effect = validated.execute
    session.begin_nested.side_effect = validated.begin_nested
    return session


def make_validated_async_connection(value: object) -> AsyncConnection:
    """Expose a validated focused connection double at a concrete repository boundary."""
    validated = validate_async_connection(value)
    connection: AsyncConnection = AsyncMock(spec=AsyncConnection)
    connection.execute.side_effect = validated.execute
    return connection


def _validate_execute_delegate(value: object) -> _AsyncExecuteDelegate:
    execute = getattr(value, "execute", None)
    if not _is_async_callable(execute):
        raise TypeError("fixture execute must be an async callable")
    if not _is_async_execute_delegate(value):
        raise TypeError("fixture execute surface is invalid")
    return value


def _validate_session_delegate(value: object) -> _AsyncSessionDelegate:
    _validate_execute_delegate(value)
    if not callable(getattr(value, "begin_nested", None)):
        raise TypeError("fixture session must expose begin_nested")
    return value  # pyright: ignore[reportReturnType]  # execute and begin_nested were validated above.


def _is_async_execute_delegate(value: object) -> TypeGuard[_AsyncExecuteDelegate]:
    execute = getattr(value, "execute", None)
    return _is_async_callable(execute)


def _is_async_callable(value: object) -> bool:
    return inspect.iscoroutinefunction(value)


class _ValidatedAsyncSession:
    def __init__(self, delegate: _AsyncSessionDelegate) -> None:
        self._delegate = delegate

    async def execute(self, statement: object, params: object = None, **kwargs: object) -> Result[Any]:
        result = await _call_execute(self._delegate.execute, statement, params, kwargs)
        return _validate_result(result)

    def begin_nested(self) -> AsyncNestedTransactionFixture:
        return _validate_nested_transaction(self._delegate.begin_nested())


class _ValidatedAsyncConnection:
    _delegate: _AsyncExecuteDelegate

    def __init__(self, delegate: _AsyncExecuteDelegate) -> None:
        self._delegate = delegate

    async def execute(self, statement: object, parameters: object = None, **kwargs: object) -> Result[Any]:
        result = await _call_execute(self._delegate.execute, statement, parameters, kwargs)
        return _validate_result(result)


async def _call_execute(
    execute: Callable[..., Awaitable[object]],
    statement: object,
    positional: object,
    kwargs: dict[str, object],
) -> object:
    if positional is None and not kwargs:
        return await execute(statement)
    return await execute(statement, positional, **kwargs)


def _validate_result(value: object) -> Any:
    if not isinstance(value, Result):
        raise TypeError("fixture execute must return sqlalchemy.engine.Result")
    return value  # pyright: ignore[reportUnknownVariableType]  # SQLAlchemy's runtime generic payload is validated by Result.


def _validate_nested_transaction(value: object) -> AsyncNestedTransactionFixture:
    if not _is_async_callable(getattr(value, "__aenter__", None)) or not _is_async_callable(
        getattr(value, "__aexit__", None)
    ):
        raise TypeError("fixture begin_nested must return an async context manager")
    return value  # pyright: ignore[reportReturnType]  # runtime async context-manager surface was validated above.


__all__ = [
    "AsyncConnectionStub",
    "AsyncConnectionFixture",
    "AsyncNestedTransactionFixture",
    "AsyncSessionFixture",
    "AsyncSessionStub",
    "S3HeadObjectFixture",
    "make_http_test_client",
    "make_validated_async_connection",
    "make_validated_async_session",
    "validate_async_connection",
    "validate_async_session",
    "validate_s3_head_object",
]

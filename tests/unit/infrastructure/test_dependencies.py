"""Tests for infrastructure dependency helpers."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.infrastructure import dependencies
from tests.unit.conftest import make_request as _make_request


class _DummyAsyncSession:
    """Minimal async session stub for generator tests."""

    def __init__(self, engine: Any):
        self.engine = engine
        self.entered = False
        self.exited = False

    async def __aenter__(self):
        self.entered = True
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, tb: Any):
        self.exited = True


@pytest.mark.asyncio
async def test_get_database_yields_session_and_closes(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_database should create a session tied to the request engine and close it afterwards."""
    engine = object()
    created_sessions: list[_DummyAsyncSession] = []

    def _session_factory(received_engine: Any):
        session = _DummyAsyncSession(received_engine)
        created_sessions.append(session)
        return session

    monkeypatch.setattr(dependencies, "AsyncSession", _session_factory)
    request = _make_request(SimpleNamespace(db_manager=SimpleNamespace(engine=engine)))

    generator = dependencies.get_database(request)
    session = await generator.__anext__()
    assert isinstance(session, _DummyAsyncSession)

    assert session is created_sessions[0]
    assert session.engine is engine
    assert session.entered is True

    await generator.aclose()
    assert session.exited is True


def test_get_openai_related_accessors() -> None:
    """Simple accessors should return state-bound singletons."""
    request = _make_request(
        SimpleNamespace(
            openai_client=object(),
            encryption_service=object(),
            password_service=object(),
            chat_service=object(),
            settings=object(),
        )
    )

    assert dependencies.get_openai_client(request) is request.app.state.openai_client
    assert dependencies.get_encryption_service(request) is request.app.state.encryption_service
    assert dependencies.get_password_service(request) is request.app.state.password_service
    assert dependencies.get_chat_service(request) is request.app.state.chat_service
    assert dependencies.get_settings(request) is request.app.state.settings


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("getter_name", "repo_attr"),
    [
        ("get_user_repository", "UserRepository"),
        ("get_api_key_repository", "ApiKeyRepository"),
    ],
)
async def test_repository_getters_return_wrapped_impl(
    monkeypatch: pytest.MonkeyPatch, getter_name: str, repo_attr: str
) -> None:
    """Repository getters should instantiate the infrastructure implementation with provided session."""
    repo_instance = object()
    repo_mock = MagicMock(return_value=repo_instance)
    monkeypatch.setattr(dependencies, repo_attr, repo_mock)
    fake_session = AsyncMock()

    getter = getattr(dependencies, getter_name)
    result = await getter(fake_session)

    repo_mock.assert_called_once_with(fake_session)
    assert result is repo_instance


def test_get_unit_of_work_builds_session_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_unit_of_work should wire a session factory that spawns fresh AsyncSession instances."""
    engine = object()
    request = _make_request(SimpleNamespace(db_manager=SimpleNamespace(engine=engine)))

    created_sessions: list[_DummyAsyncSession] = []

    def _session_factory(received_engine: Any):
        session = _DummyAsyncSession(received_engine)
        created_sessions.append(session)
        return session

    monkeypatch.setattr(dependencies, "AsyncSession", _session_factory)

    captured_factory: dict[str, Callable[[], _DummyAsyncSession]] = {}

    class _DummyUnitOfWork:
        def __init__(self, session_factory: Any):
            captured_factory["factory"] = session_factory

    monkeypatch.setattr(dependencies, "SqlAlchemyUnitOfWork", _DummyUnitOfWork)

    result = dependencies.get_unit_of_work(request)
    assert isinstance(result, _DummyUnitOfWork)

    session_factory = captured_factory["factory"]
    first_session = session_factory()
    second_session = session_factory()

    assert first_session is not second_session
    assert created_sessions[0].engine is engine
    assert created_sessions[1].engine is engine

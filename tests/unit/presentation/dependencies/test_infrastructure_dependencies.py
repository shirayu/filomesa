"""Tests for presentation infrastructure dependencies."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from pydantic import SecretStr

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.infrastructure import dependencies as infrastructure_deps
from filomesa.infrastructure.database.runtime_write_contract import (
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
)
from filomesa.presentation.dependencies import infrastructure_dependencies as deps
from filomesa.presentation.dependencies import local_credential_dependencies as credential_deps
from filomesa.presentation.dependencies import provider_model_list_dependencies as model_list_deps
from filomesa.presentation.runtime_contract import RuntimeMethod
from filomesa.presentation.runtime_route_registration import PublicRuntimeWriteRegistrationProof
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

    monkeypatch.setattr(deps, "AsyncSession", _session_factory)
    request = _make_request(SimpleNamespace(db_manager=SimpleNamespace(engine=engine)))

    generator = deps.get_database(request)
    session = await generator.__anext__()
    assert isinstance(session, _DummyAsyncSession)

    assert session is created_sessions[0]
    assert session.engine is engine
    assert session.entered is True

    await generator.aclose()
    assert session.exited is True


def test_state_accessors_return_state_objects() -> None:
    """Simple accessors should return state-bound singletons."""
    state = SimpleNamespace(
        openai_client=object(),
        encryption_service=object(),
        chat_service=object(),
        httpx_client=object(),
        provider_registry=object(),
        provider_model_list_cache=object(),
        background_task_supervisor=object(),
        runtime_resource_supervisor=object(),
        auth_config=object(),
        settings=object(),
        database_provisioning_manager=object(),
    )
    request = _make_request(state)

    assert deps.get_openai_client(request) is state.openai_client
    assert deps.get_encryption_service(request) is state.encryption_service
    assert deps.get_chat_service(request) is state.chat_service
    assert deps.get_httpx_client(request) is state.httpx_client
    assert deps.get_provider_registry(request) is state.provider_registry
    assert model_list_deps.get_provider_model_list_cache(request) is state.provider_model_list_cache
    assert deps.get_background_task_supervisor(request) is state.background_task_supervisor
    assert deps.get_runtime_resource_supervisor(request) is state.runtime_resource_supervisor
    assert deps.get_auth_config(request) is state.auth_config
    assert deps.get_settings(request) is state.settings
    assert deps.get_database_provisioning_manager(request) is state.database_provisioning_manager


def test_get_github_release_source_creates_and_reuses_process_source(monkeypatch: pytest.MonkeyPatch) -> None:
    httpx_client = object()
    state = SimpleNamespace(httpx_client=httpx_client)
    request = _make_request(state)
    constructed: list[object] = []

    def source_factory(client: object) -> object:
        constructed.append(client)
        return object()

    monkeypatch.setattr(deps, "GitHubReleaseSource", source_factory)

    first = deps.get_github_release_source(request)
    second = deps.get_github_release_source(request)

    assert first is second
    assert constructed == [httpx_client]
    assert state.github_release_source is first


def test_get_background_task_supervisor_returns_none_when_missing() -> None:
    """get_background_task_supervisor should be optional for lightweight tests."""
    request = _make_request(SimpleNamespace())

    assert deps.get_background_task_supervisor(request) is None


def test_get_runtime_resource_supervisor_records_process_level_handoff() -> None:
    """The fallback runtime-resource supervisor should record producer handoffs on app state."""
    state = SimpleNamespace()
    request = _make_request(state)
    supervisor = deps.get_runtime_resource_supervisor(request)

    supervisor.emit_runtime_resource_fatal(cause="stream-timeout")

    assert state.runtime_resource_fatal_causes == ("stream-timeout",)


def test_get_provider_registry_raises_when_missing() -> None:
    """get_provider_registry should raise ConfigurationError if not set on state."""
    request = _make_request(SimpleNamespace())

    with pytest.raises(AppException):
        deps.get_provider_registry(request)


def test_get_provider_model_list_cache_raises_when_missing() -> None:
    """The model-list cache dependency should fail closed before startup completes."""
    request = _make_request(SimpleNamespace())

    with pytest.raises(AppException) as exc_info:
        model_list_deps.get_provider_model_list_cache(request)

    assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR
    assert exc_info.value.message == "provider_model_list_cache not initialized"


def test_get_chat_stream_registry_returns_state_registry_and_rejects_missing() -> None:
    registry = object()
    assert deps.get_chat_stream_registry(_make_request(SimpleNamespace(chat_stream_registry=registry))) is registry

    with pytest.raises(AppException) as exc_info:
        deps.get_chat_stream_registry(_make_request(SimpleNamespace()))

    assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR


def test_get_litellm_context_catalog_client_returns_state_client_and_rejects_missing() -> None:
    client = object()
    request = _make_request(SimpleNamespace(litellm_context_catalog_client=client))
    assert deps.get_litellm_context_catalog_client(request) is client

    with pytest.raises(AppException) as exc_info:
        deps.get_litellm_context_catalog_client(_make_request(SimpleNamespace()))

    assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("getter_name", "repo_attr"),
    [
        ("get_user_repository", "UserRepository"),
        ("get_user_by_id_query", "UserRepository"),
        ("get_api_key_repository", "ApiKeyRepository"),
        ("get_auth_session_repository", "AuthSessionRepository"),
        ("get_chat_session_query", "ChatSessionRepositoryImpl"),
        ("get_chat_session_command", "ChatSessionRepositoryImpl"),
        ("get_chat_message_query", "ChatMessageRepositoryImpl"),
        ("get_chat_message_command", "ChatMessageRepositoryImpl"),
        ("get_user_setting_repository", "UserSettingRepositoryImpl"),
        ("get_user_setting_query", "UserSettingRepositoryImpl"),
    ],
)
async def test_repository_getters_return_wrapped_impl(
    monkeypatch: pytest.MonkeyPatch, getter_name: str, repo_attr: str
) -> None:
    """Repository getters should instantiate the infrastructure implementation with provided session."""
    repo_instance = object()
    repo_mock = MagicMock(return_value=repo_instance)
    monkeypatch.setattr(deps, repo_attr, repo_mock)
    fake_session = MagicMock()

    getter = getattr(deps, getter_name)
    result = await getter(fake_session)

    repo_mock.assert_called_once_with(fake_session)
    assert result is repo_instance


@pytest.mark.asyncio
async def test_local_credential_repository_getter_wraps_session(monkeypatch: pytest.MonkeyPatch) -> None:
    repo_instance = object()
    repo_mock = MagicMock(return_value=repo_instance)
    monkeypatch.setattr(credential_deps, "LocalCredentialRepository", repo_mock)
    fake_session = MagicMock()

    result = await credential_deps.get_local_credential_repository(fake_session)

    repo_mock.assert_called_once_with(fake_session)
    assert result is repo_instance


@pytest.mark.asyncio
async def test_get_refresh_session_repository_returns_impl(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_refresh_session_repository should return a RefreshSessionRepository wrapping the session."""
    repo_instance = object()
    repo_mock = MagicMock(return_value=repo_instance)
    monkeypatch.setattr(deps, "RefreshSessionRepository", repo_mock)
    fake_session = MagicMock()

    result = await deps.get_refresh_session_repository(fake_session)

    repo_mock.assert_called_once_with(fake_session)
    assert result is repo_instance


def test_get_refresh_token_service_returns_state_object() -> None:
    """get_refresh_token_service should return the service stored on app state."""
    refresh_token_service = object()
    request = _make_request(SimpleNamespace(refresh_token_service=refresh_token_service))

    result = deps.get_refresh_token_service(request)

    assert result is refresh_token_service


def test_get_unit_of_work_builds_session_factory(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_unit_of_work should wire a session factory that spawns AsyncSession instances."""
    engine = object()
    request = _make_request(SimpleNamespace(db_manager=SimpleNamespace(engine=engine)))

    created_sessions: list[_DummyAsyncSession] = []

    def _session_factory(received_engine: Any):
        session = _DummyAsyncSession(received_engine)
        created_sessions.append(session)
        return session

    monkeypatch.setattr(infrastructure_deps, "AsyncSession", _session_factory)

    captured_factory: dict[str, Callable[[], _DummyAsyncSession]] = {}

    class _DummyUnitOfWork:
        def __init__(self, session_factory: Any):
            captured_factory["factory"] = session_factory

    monkeypatch.setattr(infrastructure_deps, "SqlAlchemyUnitOfWork", _DummyUnitOfWork)

    assert deps.get_unit_of_work is infrastructure_deps.get_unit_of_work
    result = deps.get_unit_of_work(request)
    assert isinstance(result, _DummyUnitOfWork)

    session_factory = captured_factory["factory"]
    first_session = session_factory()
    second_session = session_factory()

    assert first_session is not second_session
    assert created_sessions[0].engine is engine
    assert created_sessions[1].engine is engine


def test_get_public_runtime_write_unit_of_work_binds_environment_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Protected writes use the dedicated epoch-aware Unit of Work."""
    epoch_token = SecretStr("test-runtime-write-token-000000000000000000000")
    engine = object()
    request = _make_request(
        SimpleNamespace(
            db_manager=SimpleNamespace(engine=engine),
            runtime_ready=True,
            settings=SimpleNamespace(runtime_write=SimpleNamespace(epoch_token=epoch_token)),
        )
    )
    captured: dict[str, object] = {}

    result_uow = object()

    class _DummyRuntimeWriteUnitOfWorkIssuer:
        def __init__(self, session_factory: Any, received_token: SecretStr, owner_proof: Any):
            captured["session_factory"] = session_factory
            captured["token"] = received_token
            captured["owner_proof"] = owner_proof

        def issue(self) -> object:
            return result_uow

    monkeypatch.setattr(deps, "RuntimeWriteUnitOfWorkIssuer", _DummyRuntimeWriteUnitOfWorkIssuer)

    result = deps.get_public_runtime_write_unit_of_work(
        request,
        PublicRuntimeWriteRegistrationProof(
            endpoint_id=RuntimeEndpointId.SESSION_DELETE,
            method=RuntimeMethod.DELETE,
            path_template="/api/sessions/{session_id}",
        ),
    )

    assert result is result_uow
    assert captured["token"] is epoch_token
    owner_proof = captured["owner_proof"]
    assert isinstance(owner_proof, RuntimeWriteOwnerProof)
    assert owner_proof.issuer_id == RuntimeWriteIssuerId.PUBLIC
    assert "session-delete" in owner_proof.identity


@pytest.mark.parametrize("runtime_ready", [False, None])
def test_public_runtime_write_unit_of_work_rejects_when_runtime_not_ready(
    monkeypatch: pytest.MonkeyPatch,
    runtime_ready: bool | None,
) -> None:
    """Public runtime writes must not receive capability when lifecycle readiness is closed."""
    epoch_token = SecretStr("test-runtime-write-token-000000000000000000000")
    state = SimpleNamespace(
        db_manager=SimpleNamespace(engine=object()),
        settings=SimpleNamespace(runtime_write=SimpleNamespace(epoch_token=epoch_token)),
    )
    if runtime_ready is not None:
        state.runtime_ready = runtime_ready
    request = _make_request(state)

    class _RejectingRuntimeWriteUnitOfWorkIssuer:
        def __init__(self, session_factory: Any, received_token: SecretStr, owner_proof: Any):
            _ = session_factory, received_token, owner_proof
            raise AssertionError("runtime write capability issuer must not be constructed when unready")

    monkeypatch.setattr(deps, "RuntimeWriteUnitOfWorkIssuer", _RejectingRuntimeWriteUnitOfWorkIssuer)

    with pytest.raises(AppException) as exc_info:
        deps.get_public_runtime_write_unit_of_work(
            request,
            PublicRuntimeWriteRegistrationProof(
                endpoint_id=RuntimeEndpointId.STREAM_OPEN,
                method=RuntimeMethod.POST,
                path_template="/api/sessions/{session_id}/messages",
            ),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Runtime is not ready for public writes"


def test_background_and_recovery_factories_have_distinct_issuer_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    epoch_token = SecretStr("test-runtime-write-token-000000000000000000000")
    app = FastAPI()
    app.state.db_manager = SimpleNamespace(engine=object())
    app.state.settings = SimpleNamespace(runtime_write=SimpleNamespace(epoch_token=epoch_token))
    request = _make_request(app.state)
    captured_issuers: list[RuntimeWriteIssuerId] = []

    class _DummyRuntimeWriteUnitOfWorkIssuer:
        def __init__(self, session_factory: Any, received_token: SecretStr, owner_proof: Any):
            _ = session_factory
            assert received_token is epoch_token
            captured_issuers.append(owner_proof.issuer_id)

        def issue(self) -> object:
            return object()

    monkeypatch.setattr(deps, "RuntimeWriteUnitOfWorkIssuer", _DummyRuntimeWriteUnitOfWorkIssuer)

    background_factory = deps.get_background_runtime_write_unit_of_work_factory(request)
    recovery_factory = deps.create_recovery_runtime_write_unit_of_work_factory(app)
    background_factory()
    recovery_factory()

    assert captured_issuers == [RuntimeWriteIssuerId.BACKGROUND, RuntimeWriteIssuerId.RECOVERY]


def test_get_database_manager_returns_state_object() -> None:
    """get_database_manager should return the manager stored on app state."""
    db_manager = object()
    request = _make_request(SimpleNamespace(db_manager=db_manager))

    assert deps.get_database_manager(request) is db_manager

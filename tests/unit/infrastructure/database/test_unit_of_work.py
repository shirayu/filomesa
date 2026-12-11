"""Tests for the SqlAlchemyUnitOfWork implementation."""

from __future__ import annotations

from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest
from pydantic import SecretStr
from pytest import MonkeyPatch
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database import unit_of_work as unit_of_work_module
from filomesa.infrastructure.database import unit_of_work_active_repositories as active_repositories_module
from filomesa.infrastructure.database.database_role_binding import DatabaseRoleBindingReceipt
from filomesa.infrastructure.database.model_lease_coordination import SqlAlchemyModelLeaseCoordination
from filomesa.infrastructure.database.runtime_write_contract import (
    DatabaseRoleId,
    RuntimeWriteIssuerId,
    RuntimeWriteOwnerProof,
)
from filomesa.infrastructure.database.unit_of_work import (
    OperatorUnitOfWork,
    RuntimeWriteUnitOfWorkIssuer,
    SqlAlchemyUnitOfWork,
)
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories
from filomesa.infrastructure.database.unit_of_work_repositories import (
    UnitOfWorkRepositoryAccessMixin,
)


def _repo_stub_factory(name: str) -> type:
    """Create a simple repository stub that records the provided session."""

    class _RepoStub:
        def __init__(self, session: AsyncSession):
            self.session = session
            self.name = name

    return _RepoStub


def _assert_repository_session(repository: object, session: AsyncSession) -> None:
    """Assert the test repository stub retained the expected session."""
    assert getattr(repository, "session", None) is session


@pytest.fixture(autouse=True)
def patch_repositories(monkeypatch: MonkeyPatch) -> None:
    """Patch repository implementations with lightweight stubs for tests."""
    repo_mapping = {
        "ChatSessionRepositoryImpl": "chat_session",
        "ChatMessageRepositoryImpl": "chat_message",
        "UserRepository": "user",
        "ApiKeyRepository": "api_key",
        "AuthSessionRepository": "auth_session",
        "RefreshSessionRepository": "refresh_session",
        "UserSettingRepositoryImpl": "user_setting",
        "UserWorkflowRepositoryImpl": "user_workflow",
        "SystemConfigRepositoryImpl": "system_config",
        "ProviderConfigRepositoryImpl": "provider_config",
        "WorkflowExecutionRepositoryImpl": "workflow_execution",
        "MediaReferenceQueryRepositoryImpl": "media_reference_query",
        "MediaAssetRepositoryImpl": "media_asset",
        "MediaAssetCleanupRepositoryImpl": "media_asset_cleanup",
        "AdminMediaScanRunRepositoryImpl": "admin_media_scan_run",
        "DurableActionRepositoryImpl": "durable_action",
        "RuntimeCutoverRepositoryImpl": "runtime_cutover",
        "LiteLLMCatalogCacheRepositoryImpl": "litellm_catalog_cache",
    }

    for attr, name in repo_mapping.items():
        monkeypatch.setattr(active_repositories_module, attr, _repo_stub_factory(name))


def _make_session_factory(session: AsyncSession) -> tuple[Callable[[], AsyncSession], list[str]]:
    """Return a session factory that records invocation order."""
    calls: list[str] = []

    def _factory() -> AsyncSession:
        calls.append("session_created")
        return session

    return _factory, calls


@pytest.mark.asyncio
async def test_unit_of_work_initializes_repositories_once() -> None:
    """Entering the context should create a session and wire repositories exactly once."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, calls = _make_session_factory(session)

    uow = SqlAlchemyUnitOfWork(session_factory)

    async with uow as active_uow:
        _assert_repository_session(active_uow.chat_session_query, session)
        _assert_repository_session(active_uow.user, session)
        _assert_repository_session(active_uow.api_key, session)

        # Segregated interfaces should point to the same underlying repository instance.
        assert active_uow.user is active_uow.user_by_id_query
        assert active_uow.auth_session_creator is active_uow.auth_session

        # Other Mixin-provided aliases point at their shared repository too.
        model_lease_repository = active_uow.model_lease
        assert active_uow.model_lease_query is model_lease_repository
        assert isinstance(active_uow.model_lease_coordination, SqlAlchemyModelLeaseCoordination)
        assert active_uow.model_lease_coordination is not model_lease_repository

        await active_uow.commit()
        session.commit.assert_awaited_once()

    # Session is created exactly once and cleaned up on exit
    assert calls == ["session_created"]
    session.close.assert_awaited_once()

    # After context exit, repositories should no longer be accessible
    with pytest.raises(RuntimeError):
        _ = uow.user


@pytest.mark.asyncio
async def test_unit_of_work_rolls_back_on_exception() -> None:
    """Exceptions inside the context should trigger rollback and still close the session."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    uow = SqlAlchemyUnitOfWork(session_factory)

    with pytest.raises(ValueError):
        async with uow:
            raise ValueError("boom")

    session.rollback.assert_awaited_once()
    session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_sync_rejects_calls_before_entering_the_unit_of_work() -> None:
    session_factory, _ = _make_session_factory(AsyncMock(spec=AsyncSession))
    uow = SqlAlchemyUnitOfWork(session_factory)

    with pytest.raises(RuntimeError, match="not entered"):
        await uow.run_sync(lambda _: None)


@pytest.mark.asyncio
async def test_runtime_write_unit_of_work_binds_role_then_sets_transaction_local_epoch_before_access(
    monkeypatch: MonkeyPatch,
) -> None:
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    token = "test-runtime-write-token-000000000000000000000"
    bind_database_role = AsyncMock(
        return_value=DatabaseRoleBindingReceipt(
            session_user="runtime_login",
            current_user="filomesa_runtime",
            database_role=DatabaseRoleId.RUNTIME,
        )
    )
    monkeypatch.setattr(unit_of_work_module, "bind_database_role", bind_database_role)
    uow = RuntimeWriteUnitOfWorkIssuer(
        session_factory,
        SecretStr(token),
        RuntimeWriteOwnerProof(
            issuer_id=RuntimeWriteIssuerId.BACKGROUND,
            identity="unit-test-background-owner",
        ),
    ).issue()

    async with uow:
        bind_database_role.assert_awaited_once_with(session, DatabaseRoleId.RUNTIME)
        statement, parameters = session.execute.await_args.args
        assert "set_config('app.runtime_write_epoch_token', :epoch_token, true)" in str(statement)
        assert token not in str(statement)
        assert parameters == {"epoch_token": token}
        assert uow.issuer_id == RuntimeWriteIssuerId.BACKGROUND
        assert uow.database_role_binding.session_user == "runtime_login"
        assert uow.chat_session_command is uow.chat_session_query
        assert uow.chat_message_command is uow.chat_message_query
        _assert_repository_session(uow.durable_action, session)


@pytest.mark.asyncio
async def test_operator_unit_of_work_binds_operator_role_before_repository_access(monkeypatch: MonkeyPatch) -> None:
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    bind_database_role = AsyncMock(
        return_value=DatabaseRoleBindingReceipt(
            session_user="operator_login",
            current_user="filomesa_operator",
            database_role=DatabaseRoleId.OPERATOR,
        )
    )
    monkeypatch.setattr(unit_of_work_module, "bind_database_role", bind_database_role)
    uow = OperatorUnitOfWork(session_factory)

    async with uow:
        bind_database_role.assert_awaited_once_with(session, DatabaseRoleId.OPERATOR)
        assert uow.database_role_binding.session_user == "operator_login"
        _assert_repository_session(uow.runtime_cutover, session)


@pytest.mark.asyncio
async def test_role_binding_failure_rolls_back_and_closes_the_unentered_uow(monkeypatch: MonkeyPatch) -> None:
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    monkeypatch.setattr(
        unit_of_work_module,
        "bind_database_role",
        AsyncMock(side_effect=AppException(ServerErrorCode.CONFIGURATION_ERROR, "wrong role")),
    )
    uow = OperatorUnitOfWork(session_factory)

    with pytest.raises(AppException, match="wrong role"):
        await uow.__aenter__()

    session.rollback.assert_awaited_once()
    session.close.assert_awaited_once()
    with pytest.raises(RuntimeError):
        _ = uow.runtime_cutover


def test_repository_access_is_segregated_by_capability() -> None:
    session_factory, _ = _make_session_factory(AsyncMock(spec=AsyncSession))
    generic_uow = SqlAlchemyUnitOfWork(session_factory)
    runtime_uow = RuntimeWriteUnitOfWorkIssuer(
        session_factory,
        SecretStr("test-runtime-write-token-000000000000000000000"),
        RuntimeWriteOwnerProof(
            issuer_id=RuntimeWriteIssuerId.RECOVERY,
            identity="unit-test-recovery-owner",
        ),
    ).issue()
    operator_uow = OperatorUnitOfWork(session_factory)

    for property_name in (
        "chat_session_command",
        "chat_message_command",
        "workflow_execution_command",
        "durable_action",
        "durable_action_stop",
        "durable_action_recovery",
    ):
        assert hasattr(type(runtime_uow), property_name)
        with pytest.raises(AppException, match="runtime-write capability"):
            getattr(generic_uow, property_name)
        with pytest.raises(AppException, match="runtime-write capability"):
            getattr(operator_uow, property_name)

    generic_session = AsyncMock(spec=AsyncSession)
    generic_uow._repositories = ActiveRepositories.create(generic_session)
    assert getattr(generic_uow.durable_action_query, "session", None) is generic_session
    for property_name in ("runtime_cutover", "runtime_cutover_creator"):
        assert hasattr(type(operator_uow), property_name)
        with pytest.raises(AppException, match="operator composition root"):
            getattr(generic_uow, property_name)
        with pytest.raises(AppException, match="operator composition root"):
            getattr(runtime_uow, property_name)


@pytest.mark.asyncio
async def test_unit_of_work_rejects_nested_enter_without_replacing_session() -> None:
    """Entering an active UnitOfWork again should not replace or leak its session."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, calls = _make_session_factory(session)
    uow = SqlAlchemyUnitOfWork(session_factory)

    async with uow as active_uow:
        with pytest.raises(RuntimeError, match="UnitOfWork already entered"):
            await active_uow.__aenter__()

        assert calls == ["session_created"]
        await active_uow.commit()

    session.commit.assert_awaited_once()
    session.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_unit_of_work_exit_without_session_is_noop() -> None:
    """Exiting without an active session should not attempt cleanup calls."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    uow = SqlAlchemyUnitOfWork(session_factory)

    await uow.__aexit__(None, None, None)

    session.close.assert_not_called()


@pytest.mark.asyncio
async def test_unit_of_work_guards_access_outside_context() -> None:
    """Accessing repositories or commit/rollback before entering should raise errors."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    uow = SqlAlchemyUnitOfWork(session_factory)

    with pytest.raises(RuntimeError):
        _ = uow.user

    with pytest.raises(RuntimeError):
        await uow.commit()

    with pytest.raises(RuntimeError):
        await uow.rollback()


@pytest.mark.asyncio
async def test_unit_of_work_all_repository_properties_require_context() -> None:
    """All repository properties should raise RuntimeError when accessed outside context."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    uow = SqlAlchemyUnitOfWork(session_factory)

    property_names = [
        "api_key",
        "refresh_session",
        "auth_session",
        "auth_session_active_query",
        "auth_session_target",
        "refresh_session_target_revoker",
        "auth_session_creator",
        "auth_session_user_revoker",
        "user_setting",
        "system_config",
        "user_by_id_query",
        "user_command",
        "chat_session_query",
        "chat_session_retention_query",
        "chat_message_query",
        "chat_message_list",
        "chat_message_by_id_query",
        "media_reference_query",
        "media_asset",
        "media_asset_command",
        "media_asset_lock",
        "media_asset_list",
        "media_asset_cleanup",
        "admin_media_scan_run",
        "user_setting_query",
        "user_setting_command",
        "user_workflow_query",
        "user_workflow_command",
        "workflow_execution_query",
        "provider_config_query",
        "provider_config_readback_query",
        "provider_config_command",
    ]

    for property_name in property_names:
        with pytest.raises(RuntimeError, match="UnitOfWork not entered"):
            getattr(uow, property_name)


def test_unit_of_work_repository_access_mixin_repos_returns_repositories(patch_repositories: None) -> None:
    """UnitOfWorkRepositoryAccessMixin._repos should return the stored ActiveRepositories."""
    del patch_repositories  # side-effect fixture: registers test repository implementations

    class _MinimalMixin(UnitOfWorkRepositoryAccessMixin):
        def __init__(self, repos: ActiveRepositories) -> None:
            self._repositories = repos

    session = AsyncMock(spec=AsyncSession)
    repos = ActiveRepositories.create(session)
    mixin = _MinimalMixin(repos)

    assert mixin._repos is repos
    assert mixin.user is repos.user
    assert mixin.auth_session is repos.auth_session
    assert mixin.admin_media_scan_run is repos.admin_media_scan_run


@pytest.mark.asyncio
async def test_unit_of_work_refresh_session_segregated_interfaces() -> None:
    """refresh_session_creator and refresh_session_user_revoker must alias the same repository."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    uow = SqlAlchemyUnitOfWork(session_factory)

    async with uow:
        assert uow.refresh_session_creator is uow.refresh_session
        assert uow.refresh_session_user_revoker is uow.refresh_session


@pytest.mark.asyncio
async def test_unit_of_work_auth_session_segregated_interfaces() -> None:
    """auth_session_creator and auth_session_user_revoker must alias the same repository."""
    session = AsyncMock(spec=AsyncSession)
    session_factory, _ = _make_session_factory(session)
    uow = SqlAlchemyUnitOfWork(session_factory)

    async with uow:
        assert uow.auth_session_creator is uow.auth_session
        assert uow.auth_session_user_revoker is uow.auth_session
        assert uow.auth_session_family_revoker is uow.auth_session

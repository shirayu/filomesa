"""Behavioral coverage for the setup-only application boundary."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import BackgroundTasks, FastAPI
from pydantic import SecretStr, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from filomesa.domain.repositories.setup_completion_repository import SetupCompletionOutcome
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.presentation.schemas.requests.setup import CompleteSetupRequest
from filomesa.presentation.setup_server import router as router_module
from filomesa.presentation.setup_server import static as static_module
from filomesa.presentation.setup_server.app_factory import create_setup_app
from filomesa.presentation.setup_server.dependencies import get_setup_password_service, get_setup_unit_of_work
from filomesa.presentation.setup_server.lifecycle import setup_server_lifespan
from filomesa.presentation.setup_server.liveness import get_setup_health
from filomesa.presentation.setup_server.static import mount_setup_static_assets
from tests.unit.stubs.domain_services import StubPasswordHasher, StubPasswordService
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _request(*, headers: list[tuple[bytes, bytes]] | None = None) -> Request:
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/setup/complete",
            "scheme": "http",
            "server": ("setup.test", 80),
            "headers": headers or [],
        }
    )


def test_setup_app_mounts_static_assets_only_when_requested(tmp_path: Path) -> None:
    static_dir = tmp_path / "setup"
    static_dir.mkdir()
    app = create_setup_app(database_url="postgresql+asyncpg://db/app", static_dir=static_dir)

    assert any(getattr(route, "name", None) == "setup-static" for route in app.routes)

    missing_app = FastAPI()
    assert mount_setup_static_assets(missing_app, tmp_path / "missing") is False


def test_default_setup_static_dir_prefers_packaged_build(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    package_root = tmp_path / "filomesa"
    packaged_dir = package_root / "dist" / "setup"
    packaged_dir.mkdir(parents=True)
    import filomesa

    monkeypatch.setattr(filomesa, "__file__", str(package_root / "__init__.py"))
    assert static_module.get_default_setup_static_dir() == packaged_dir


@pytest.mark.asyncio
async def test_setup_lifespan_owns_database_manager_and_hasher(monkeypatch: pytest.MonkeyPatch) -> None:
    module = __import__("filomesa.presentation.setup_server.lifecycle", fromlist=["setup_server_lifespan"])
    manager = MagicMock()
    manager.close = AsyncMock()
    hasher = MagicMock()
    monkeypatch.setattr(module, "DatabaseManager", MagicMock(return_value=manager))
    monkeypatch.setattr(module, "BoundedPasswordHasher", MagicMock(return_value=hasher))

    app = FastAPI()
    app.state.setup_database_url = "postgresql+asyncpg://db/app"
    async with setup_server_lifespan(app):
        assert app.state.db_manager is manager
        assert app.state.password_hasher is hasher
        assert app.state.setup_completed is False

    hasher.close.assert_called_once_with()
    manager.close.assert_awaited_once_with()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state", "expected_completed", "expected_exit"),
    [
        (None, False, False),
        (SimpleNamespace(status=InstallationStatus.PENDING), False, False),
        (SimpleNamespace(status=InstallationStatus.COMPLETED), True, True),
    ],
)
async def test_setup_server_stops_recreated_server_after_completed_installation(
    monkeypatch: pytest.MonkeyPatch,
    state: object,
    expected_completed: bool,
    expected_exit: bool,
) -> None:
    module = __import__(
        "filomesa.presentation.setup_server.lifecycle", fromlist=["_stop_when_setup_is_already_complete"]
    )

    class FakeSession:
        async def __aenter__(self) -> FakeSession:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

    repository = MagicMock()
    repository.get = AsyncMock(return_value=state)
    monkeypatch.setattr(module, "AsyncSession", MagicMock(return_value=FakeSession()))
    monkeypatch.setattr(module, "InstallationRepositoryImpl", MagicMock(return_value=repository))

    app = FastAPI()
    app.state.uvicorn_server = SimpleNamespace(should_exit=False)
    app.state.setup_completed = False
    db_manager = SimpleNamespace(engine=object())

    await module._stop_when_setup_is_already_complete(app, db_manager)

    assert app.state.setup_completed is expected_completed
    assert app.state.uvicorn_server.should_exit is expected_exit
    repository.get.assert_awaited_once_with()


def test_setup_dependencies_use_app_lifetime_resources() -> None:
    db_manager = MagicMock()
    hasher = MagicMock()
    request = _request()
    request.scope["app"] = SimpleNamespace(state=SimpleNamespace(db_manager=db_manager, password_hasher=hasher))

    uow = get_setup_unit_of_work(request)
    password_service = get_setup_password_service(request)

    assert uow is not None
    assert isinstance(password_service, PasswordDomainService)
    assert isinstance(uow._session_factory(), AsyncSession)  # pyright: ignore[reportUnknownMemberType, reportAttributeAccessIssue]  # infrastructure UOW exposes its session factory


@pytest.mark.asyncio
async def test_setup_routes_return_status_and_schedule_shutdown() -> None:
    installation = MagicMock()
    installation.get = AsyncMock(return_value=SimpleNamespace(status=InstallationStatus.COMPLETED))
    uow = StubUnitOfWork(installation=installation)
    status = await router_module.get_setup_status(uow)
    assert status.installation_status is InstallationStatus.COMPLETED

    class _Completion:
        async def admit(self, **_: object) -> SetupCompletionOutcome:
            return SetupCompletionOutcome.OK

        async def complete(self, **_: object) -> SetupCompletionOutcome:
            return SetupCompletionOutcome.OK

    completion_uow = StubUnitOfWork(setup_completion=_Completion())
    password_service = PasswordDomainService(StubPasswordService(), StubPasswordHasher())
    app = FastAPI()
    app.state.setup_completed = False
    app.state.uvicorn_server = SimpleNamespace(should_exit=False)
    http_request = _request()
    http_request.scope["app"] = app
    background_tasks = BackgroundTasks()
    request = CompleteSetupRequest(
        claim_generation=1,
        claim_token=SecretStr("A" * 22),
        admin_username="admin",
        admin_password=SecretStr("Str0ng-Passw0rd!"),
    )

    response = await router_module.post_setup_complete(
        request,
        http_request,
        background_tasks,
        completion_uow,
        password_service,
    )

    assert response.admin_username == "admin"
    assert app.state.setup_completed is True
    assert len(background_tasks.tasks) == 1
    await background_tasks.tasks[0].func(*background_tasks.tasks[0].args, **background_tasks.tasks[0].kwargs)
    assert app.state.uvicorn_server.should_exit is True
    no_server_request = _request()
    no_server_app = FastAPI()
    no_server_request.scope["app"] = no_server_app
    await router_module._signal_graceful_shutdown(no_server_request)


@pytest.mark.parametrize("claim_token", ["A" * 23, "\u00e9" + "A" * 21])
def test_complete_setup_request_rejects_invalid_claim_token_shape(claim_token: str) -> None:
    with pytest.raises(ValidationError):
        CompleteSetupRequest(
            claim_generation=1,
            claim_token=SecretStr(claim_token),
            admin_username="admin",
            admin_password=SecretStr("Str0ng-Passw0rd!"),
        )


def test_complete_setup_request_accepts_issued_claim_token_shape() -> None:
    request = CompleteSetupRequest(
        claim_generation=1,
        claim_token=SecretStr("A" * 22),
        admin_username="admin",
        admin_password=SecretStr("Str0ng-Passw0rd!"),
    )

    assert request.claim_token.get_secret_value() == "A" * 22


@pytest.mark.asyncio
async def test_setup_liveness_is_available() -> None:
    assert (await get_setup_health()).status == "ok"
